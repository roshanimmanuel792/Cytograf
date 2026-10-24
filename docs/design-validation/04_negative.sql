-- Each statement must FAIL with the expected SQLSTATE; the harness reports PASS/FAIL per case.
\set ON_ERROR_STOP on
CREATE FUNCTION expect_error(label text, stmt text, expected_state text) RETURNS text LANGUAGE plpgsql AS $$
BEGIN
  EXECUTE stmt;
  RETURN 'FAIL  ' || label || ' (statement succeeded)';
EXCEPTION WHEN OTHERS THEN
  RETURN CASE WHEN SQLSTATE = expected_state THEN 'PASS  ' ELSE 'FAIL  ' END
         || label || ' [' || SQLSTATE || '] ' || left(SQLERRM, 90);
END $$;

SELECT r FROM (VALUES
 (expect_error('duplicate content checksum (W1)',
   $s$INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) SELECT 1, 'dup', content_checksum FROM dataset_versions WHERE dataset_version_id = 1$s$, '23505')),
 (expect_error('malformed checksum',
   $s$INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'bad', 'XYZ')$s$, '23514')),
 (expect_error('path traversal in relative_path',
   $s$INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) VALUES (1, '../etc/passwd', 'other', 'x', repeat('a', 64), 1)$s$, '23514')),
 (expect_error('second live job for same idempotency key',
   $s$INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'GSE301720@small-files')$s$, '23505')),
 (expect_error('terminal job cannot change',
   $s$UPDATE import_jobs SET status = 'running' WHERE import_job_id = 1$s$, '23514')),
 (expect_error('succeeded without dataset version',
   $s$UPDATE import_jobs SET status = 'succeeded', finished_at = now() WHERE import_job_id = 2$s$, '23514')),
 (expect_error('job points at a version of ANOTHER dataset (composite FK)',
   $s$WITH d AS (INSERT INTO datasets (source_id, accession, title) VALUES (1, 'OTHER', 't') RETURNING dataset_id)
      INSERT INTO import_jobs (dataset_id, idempotency_key, status, dataset_version_id, started_at, finished_at)
      SELECT dataset_id, 'x-ds', 'succeeded', 1, now(), now() FROM d$s$, '23503')),
 (expect_error('label value outside vocabulary',
   $s$UPDATE subject_labels SET value = 'Maybe' WHERE subject_id = 1$s$, '23503')),
 (expect_error('subject from another dataset version in a split (composite FK)',
   $s$WITH s AS (INSERT INTO subjects (dataset_version_id, subject_key) VALUES (2, 'P-OTHER') RETURNING subject_id)
      INSERT INTO split_assignments SELECT 1, 1, 0, subject_id, 'train' FROM s$s$, '23503')),
 (expect_error('subject in train and test in the same fold (PK)',
   $s$INSERT INTO split_assignments VALUES (1, 1, 0, 1, 'train')$s$, '23505')),
 (expect_error('subject tested twice in one split (partial unique)',
   $s$INSERT INTO split_assignments VALUES (1, 1, 1, 1, 'test') ON CONFLICT (split_id, fold, subject_id) DO UPDATE SET partition = 'test'$s$, '23505')),
 (expect_error('evaluation on feature set from another dataset version (composite FK)',
   $s$INSERT INTO evaluation_runs (experiment_id, split_id, model_config_id, feature_set_id, dataset_version_id, code_revision, environment) VALUES (1, 1, 1, 1, 2, 'def5678', '{}')$s$, '23503')),
 (expect_error('duplicate aggregate metric (NULLS NOT DISTINCT)',
   $s$INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects) VALUES (1, 'roc_auc', 'test', NULL, 0.9, 8)$s$, '23505')),
 (expect_error('NaN metric value',
   $s$INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects) VALUES (1, 'roc_auc', 'test', 0, 'NaN', 1)$s$, '23514')),
 (expect_error('metric without independent-unit count',
   $s$INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects) VALUES (1, 'roc_auc', 'test', 1, 0.5, 0)$s$, '23514')),
 (expect_error('CI not containing the value',
   $s$INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, ci_low, ci_high, ci_method, n_subjects) VALUES (1, 'roc_auc', 'test', 2, 0.5, 0.6, 0.9, 'bootstrap', 1)$s$, '23514')),
 (expect_error('delete provenance parent (RESTRICT)',
   $s$DELETE FROM dataset_versions WHERE dataset_version_id = 1$s$, '23001')),
 (expect_error('synthetic benchmark run without seed',
   $s$INSERT INTO benchmark_scenarios (name, version, workload_id, question) VALUES ('s', 1, 'W3', 'q');
      INSERT INTO benchmark_runs (benchmark_scenario_id, scale_profile, is_synthetic, schema_revision, pg_version, environment, cache_protocol, warmup_count, repetitions)
      VALUES (1, 'S', true, 'r', '18', '{}', 'warm', 2, 5)$s$, '23514'))
) t(r);

\echo '== illegal transition test (two-step: insert pending, then jump to succeeded)'
INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'jump-key');
SELECT expect_error('illegal transition pending -> succeeded',
  $s$UPDATE import_jobs SET status = 'succeeded', started_at = now(), finished_at = now(), dataset_version_id = 1 WHERE idempotency_key = 'jump-key'$s$, '23514');

\echo '== atomic rollback: failure mid-registration leaves no version row'
SELECT count(*) AS versions_before FROM dataset_versions;
DO $$
BEGIN
  INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'v3', repeat('b', 64));
  INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size)
    VALUES (currval(pg_get_serial_sequence('dataset_versions', 'dataset_version_id')), 'ok.txt', 'other', 'x', repeat('c', 64), -1);  -- injected failure
EXCEPTION WHEN check_violation THEN RAISE NOTICE 'registration failed as injected: %', SQLERRM;
END $$;
SELECT count(*) AS versions_after FROM dataset_versions;

\echo '== least privilege: app role cannot rewrite results or forge audit rows'
SET ROLE omnievidence_app;
SELECT expect_error('app UPDATE metrics', $s$UPDATE metrics SET value = 1 WHERE metric_id = 1$s$, '42501');
SELECT expect_error('app DELETE dataset_files', $s$DELETE FROM dataset_files WHERE dataset_file_id = 1$s$, '42501');
SELECT expect_error('app INSERT audit_events', $s$INSERT INTO audit_events (actor, action, entity_table, entity_id) VALUES ('x', 'forged', 't', 1)$s$, '42501');
-- ...but status transitions still write audit rows through the SECURITY DEFINER trigger
UPDATE import_jobs SET status = 'running', started_at = now() WHERE idempotency_key = 'jump-key';
RESET ROLE;
SELECT action, entity_table, entity_id FROM audit_events ORDER BY audit_event_id DESC LIMIT 1;
