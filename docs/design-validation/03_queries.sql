\set ON_ERROR_STOP on
\pset footer off

\echo '== Q1 / W1 register version idempotently (2nd call returns existing id, created=false)'
PREPARE register_version(bigint, text, text) AS
WITH ins AS (
  INSERT INTO dataset_versions (dataset_id, version_label, content_checksum)
  VALUES ($1, $2, $3)
  ON CONFLICT (dataset_id, content_checksum) DO NOTHING
  RETURNING dataset_version_id, true AS created
)
SELECT dataset_version_id, created FROM ins
UNION ALL
SELECT dataset_version_id, false FROM dataset_versions
WHERE dataset_id = $1 AND content_checksum = $3 AND NOT EXISTS (SELECT 1 FROM ins);
SELECT content_checksum AS v1_checksum FROM dataset_versions WHERE dataset_version_id = 1 \gset
EXECUTE register_version(1, 'v1-small-files-again', :'v1_checksum');
SELECT count(*) AS versions_still FROM dataset_versions;

\echo '== Q1b / W1 manifest checksum recomputed in SQL equals the stored content_checksum'
PREPARE verify_manifest(bigint) AS
SELECT dv.dataset_version_id,
       encode(sha256(convert_to(string_agg(f.relative_path || E'\t' || f.sha256 || E'\n', '' ORDER BY f.relative_path COLLATE "C"), 'UTF8')), 'hex')
         = dv.content_checksum AS manifest_matches,
       count(*) AS n_files, sum(f.byte_size) AS total_bytes
FROM dataset_versions dv JOIN dataset_files f ON f.dataset_version_id = dv.dataset_version_id
WHERE dv.dataset_version_id = $1
GROUP BY dv.dataset_version_id, dv.content_checksum;
EXECUTE verify_manifest(1);

\echo '== Q2 / W2 import status for a dataset (latest attempt per idempotency key)'
PREPARE import_status(text) AS
SELECT DISTINCT ON (j.idempotency_key)
       j.idempotency_key, j.status, j.dataset_version_id, j.started_at IS NOT NULL AS started,
       j.finished_at - j.started_at AS duration, j.error_summary
FROM import_jobs j JOIN datasets d ON d.dataset_id = j.dataset_id
WHERE d.accession = $1
ORDER BY j.idempotency_key, j.requested_at DESC, j.import_job_id DESC;
EXECUTE import_status('GSE301720');

\echo '== Q3 / W3 lineage: metric -> run -> config/split/features -> artifact -> processing run -> pipeline -> dataset version'
PREPARE metric_lineage(bigint) AS
SELECT m.metric_id, m.metric_name, m.value, m.n_subjects,
       er.evaluation_run_id, er.code_revision AS eval_revision,
       mc.family AS model_family, left(mc.config_hash, 12) AS model_cfg,
       s.strategy, s.n_folds,
       fs.feature_family, fs.version AS fs_version,
       a.uri AS artifact_uri, left(a.sha256, 12) AS artifact_sha,
       pr.processing_run_id, pv.pipeline_name, pv.version AS pipeline_version, pv.code_revision AS pipeline_revision,
       dv.version_label, left(dv.content_checksum, 12) AS content_checksum, d.accession
FROM metrics m
JOIN evaluation_runs er  ON er.evaluation_run_id = m.evaluation_run_id
JOIN model_configs mc    ON mc.model_config_id = er.model_config_id
JOIN splits s            ON s.split_id = er.split_id
JOIN feature_sets fs     ON fs.feature_set_id = er.feature_set_id
JOIN artifacts a         ON a.artifact_id = fs.artifact_id
JOIN processing_runs pr  ON pr.processing_run_id = a.processing_run_id
JOIN pipeline_versions pv ON pv.pipeline_version_id = pr.pipeline_version_id
JOIN dataset_versions dv ON dv.dataset_version_id = pr.dataset_version_id
JOIN datasets d          ON d.dataset_id = dv.dataset_id
WHERE m.metric_id = $1;
\x on
EXECUTE metric_lineage(1);
\x off

\echo '== Q4 / W13 reverse lineage (impact analysis): everything derived from a dataset version'
PREPARE version_impact(bigint) AS
SELECT e.name AS experiment, count(DISTINCT a.artifact_id) AS artifacts, count(DISTINCT fs.feature_set_id) AS feature_sets,
       count(DISTINCT er.evaluation_run_id) AS evaluation_runs, count(m.metric_id) AS metrics
FROM processing_runs pr
JOIN artifacts a        ON a.processing_run_id = pr.processing_run_id
JOIN feature_sets fs    ON fs.artifact_id = a.artifact_id
JOIN evaluation_runs er ON er.feature_set_id = fs.feature_set_id
JOIN experiments e      ON e.experiment_id = er.experiment_id
LEFT JOIN metrics m     ON m.evaluation_run_id = er.evaluation_run_id
WHERE pr.dataset_version_id = $1
GROUP BY e.name ORDER BY e.name;
EXECUTE version_impact(1);

\echo '== Q5 / W4 cohort summary with GROUPING SETS; missing labels kept distinct from totals'
PREPARE cohort_summary(bigint, text) AS
WITH lab AS (
  SELECT su.subject_id, sl.value AS label_value
  FROM subjects su
  LEFT JOIN label_definitions ld ON ld.dataset_version_id = su.dataset_version_id AND ld.name = $2
  LEFT JOIN subject_labels sl    ON sl.subject_id = su.subject_id AND sl.label_definition_id = ld.label_definition_id
  WHERE su.dataset_version_id = $1
), per_sample AS (
  SELECT lab.subject_id, lab.label_value, sa.sample_id, sa.tissue_site,
         count(ts.section_id) AS n_sections, sum(ts.n_spots_in_tissue) AS n_spots,
         count(ts.section_id) FILTER (WHERE ts.slide_key IS NULL) AS n_slide_unknown
  FROM lab JOIN samples sa ON sa.subject_id = lab.subject_id
  LEFT JOIN tissue_sections ts ON ts.sample_id = sa.sample_id
  GROUP BY lab.subject_id, lab.label_value, sa.sample_id, sa.tissue_site
)
SELECT CASE WHEN grouping(label_value) = 1 THEN '(all)' ELSE coalesce(label_value, '(missing)') END AS label,
       CASE WHEN grouping(tissue_site) = 1 THEN '(all)' ELSE tissue_site END AS tissue_site,
       count(DISTINCT subject_id) AS n_subjects, count(*) AS n_samples, sum(n_sections) AS n_sections,
       sum(n_spots) AS n_spots, sum(n_slide_unknown) AS n_slide_unknown
FROM per_sample
GROUP BY GROUPING SETS ((label_value, tissue_site), (label_value), ())
ORDER BY grouping(label_value), label, grouping(tissue_site), tissue_site;
EXECUTE cohort_summary(1, 'response status');

\echo '== Q6 / W15 patient-level cohort comparison (aggregate per subject FIRST, then per group: no pseudo-replication)'
PREPARE cohort_compare(bigint, text) AS
WITH per_subject AS (
  SELECT su.subject_id, sl.value AS label_value, sum(ts.n_spots_in_tissue) AS spots
  FROM subjects su
  JOIN label_definitions ld ON ld.dataset_version_id = su.dataset_version_id AND ld.name = $2
  JOIN subject_labels sl    ON sl.subject_id = su.subject_id AND sl.label_definition_id = ld.label_definition_id
  JOIN samples sa           ON sa.subject_id = su.subject_id
  JOIN tissue_sections ts   ON ts.sample_id = sa.sample_id
  WHERE su.dataset_version_id = $1
  GROUP BY su.subject_id, sl.value
)
SELECT label_value, count(*) AS n_subjects,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY spots) AS median_spots_per_subject,
       min(spots) AS min_spots, max(spots) AS max_spots
FROM per_subject GROUP BY label_value ORDER BY label_value;
EXECUTE cohort_compare(1, 'response status');

\echo '== Q7 / W5 rank runs within comparable task (same experiment, split, metric, partition, aggregate); direction from metric_definitions'
PREPARE rank_runs(text) AS
WITH comparable AS (
  SELECT er.experiment_id, er.split_id, er.evaluation_run_id, fs.feature_family, mc.family AS model_family,
         m.metric_name, md.higher_is_better, m.value, m.n_subjects
  FROM metrics m
  JOIN metric_definitions md ON md.metric_name = m.metric_name
  JOIN evaluation_runs er    ON er.evaluation_run_id = m.evaluation_run_id AND er.status = 'succeeded'
  JOIN feature_sets fs       ON fs.feature_set_id = er.feature_set_id
  JOIN model_configs mc      ON mc.model_config_id = er.model_config_id
  WHERE m.metric_name = $1 AND m.partition = 'test' AND m.fold IS NULL
)
SELECT experiment_id, split_id, evaluation_run_id, feature_family, model_family, metric_name, value, n_subjects,
       rank() OVER w AS rank_in_task,
       count(*) OVER (PARTITION BY experiment_id, split_id) AS runs_in_task,
       value - first_value(value) OVER w AS diff_from_best
FROM comparable
WINDOW w AS (PARTITION BY experiment_id, split_id ORDER BY CASE WHEN higher_is_better THEN -value ELSE value END)
ORDER BY experiment_id, split_id, rank_in_task, evaluation_run_id;
EXECUTE rank_runs('roc_auc');
EXECUTE rank_runs('log_loss');

\echo '== Q8 / W6 stale jobs, artifacts of non-succeeded runs, artifacts never used (anti-join); as_of is a parameter, not now()'
PREPARE health_check(timestamptz, interval) AS
SELECT 'stale_import_job' AS finding, import_job_id AS id, status, started_at
FROM import_jobs WHERE status = 'running' AND started_at < $1 - $2
UNION ALL
SELECT 'failed_import_job', import_job_id, status, started_at
FROM import_jobs j WHERE status = 'failed'
  AND NOT EXISTS (SELECT 1 FROM import_jobs k WHERE k.idempotency_key = j.idempotency_key AND k.status = 'succeeded')
UNION ALL
SELECT 'artifact_of_unsucceeded_run', a.artifact_id, pr.status, pr.started_at
FROM artifacts a JOIN processing_runs pr ON pr.processing_run_id = a.processing_run_id WHERE pr.status <> 'succeeded'
UNION ALL
SELECT 'artifact_without_feature_set', a.artifact_id, NULL, a.created_at
FROM artifacts a WHERE NOT EXISTS (SELECT 1 FROM feature_sets fs WHERE fs.artifact_id = a.artifact_id)
ORDER BY 1, 2;
EXECUTE health_check('2026-10-21 12:00+00', '6 hours');

\echo '== Q9 / W7 version diff (FULL JOIN on relative_path)'
PREPARE version_diff(bigint, bigint) AS
SELECT coalesce(a.relative_path, b.relative_path) AS relative_path,
       CASE WHEN a.relative_path IS NULL THEN 'added'
            WHEN b.relative_path IS NULL THEN 'removed'
            ELSE 'changed' END AS change
FROM (SELECT relative_path, sha256 FROM dataset_files WHERE dataset_version_id = $1) a
FULL JOIN (SELECT relative_path, sha256 FROM dataset_files WHERE dataset_version_id = $2) b
  ON a.relative_path = b.relative_path
WHERE a.sha256 IS DISTINCT FROM b.sha256
ORDER BY change, relative_path;
EXECUTE version_diff(1, 2);

\echo '== Q10 / W8 operational time series (date_bin, ordered-set aggregate with FILTER)'
PREPARE ops_series(timestamptz, timestamptz, interval) AS
SELECT kind, date_bin($3, started_at, $1) AS bucket, status, count(*) AS n,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM finished_at - started_at))
         FILTER (WHERE finished_at IS NOT NULL) AS median_seconds
FROM (SELECT 'processing' AS kind, started_at, finished_at, status FROM processing_runs
      UNION ALL
      SELECT 'evaluation', started_at, finished_at, status FROM evaluation_runs) r
WHERE started_at >= $1 AND started_at < $2
GROUP BY kind, bucket, status ORDER BY kind, bucket, status;
EXECUTE ops_series('2026-10-21 00:00+00', '2026-10-22 00:00+00', '1 hour');

\echo '== Q11 / W14 audit: state history with time spent in previous state (LAG)'
PREPARE audit_history(text, bigint) AS
SELECT audit_event_id, action, details ->> 'from' AS from_status,
       event_time - lag(event_time) OVER (ORDER BY audit_event_id) AS since_previous_event
FROM audit_events WHERE entity_table = $1 AND entity_id = $2
ORDER BY audit_event_id;
EXECUTE audit_history('import_jobs', 3);

\echo '== Q12 / W14 audit rollup: transitions per table and target state'
SELECT entity_table, action, count(*) FROM audit_events GROUP BY entity_table, action ORDER BY 1, 2;

\echo '== Q13 split leakage check: subjects in train AND test within one fold (must be empty), and fold coverage'
SELECT split_id, fold, count(*) FILTER (WHERE partition = 'test') AS n_test, count(*) FILTER (WHERE partition = 'train') AS n_train
FROM split_assignments GROUP BY split_id, fold ORDER BY fold LIMIT 3;
SELECT s.split_id, s.n_folds, count(DISTINCT sa.fold) AS folds_present,
       count(DISTINCT sa.subject_id) FILTER (WHERE sa.partition = 'test') AS subjects_tested
FROM splits s JOIN split_assignments sa ON sa.split_id = s.split_id GROUP BY s.split_id, s.n_folds;
