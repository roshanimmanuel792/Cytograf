-- SYNTHETIC benchmark data generator (docs/benchmark-protocol.md). Run on a freshly migrated, empty database.
-- Parameters are session settings set by benchmarks/run.py: bench.seed, bench.n_dv, bench.n_pr, bench.n_eval,
-- bench.n_jobs, bench.live_every (1 in N jobs left running), bench.layout ('ordered' | 'shuffled').
-- Identity ids start at 1, so child rows address parents arithmetically; every FK still checks them.
SELECT setseed(current_setting('bench.seed')::float8);

INSERT INTO data_sources (name, base_url) VALUES ('SYNTHETIC', 'synthetic://');
INSERT INTO datasets (source_id, accession, title) VALUES (1, 'SYN-1', 'SYNTHETIC benchmark dataset');
INSERT INTO dataset_versions (dataset_id, version_label, content_checksum)
SELECT 1, 'v' || i, encode(sha256(convert_to('v' || i, 'UTF8')), 'hex')
FROM generate_series(1, current_setting('bench.n_dv')::int) i;

INSERT INTO pipeline_versions (pipeline_name, version, code_revision, environment)
VALUES ('synthetic-pipeline', '1.0.0', 'abc1234', '{"synthetic": true}');

-- started_at is either correlated with physical order (append-only) or a random permutation of the same range (B4).
CREATE TEMP TABLE t AS
SELECT i, timestamptz '2026-01-01 00:00+00' + make_interval(mins => CASE current_setting('bench.layout')
         WHEN 'ordered' THEN i ELSE (random() * current_setting('bench.n_pr')::int)::int END) AS started_at
FROM generate_series(1, current_setting('bench.n_pr')::int) i;
INSERT INTO processing_runs (pipeline_version_id, dataset_version_id, config, config_hash, status, started_at, finished_at)
SELECT 1, 1 + (i - 1) % current_setting('bench.n_dv')::int, '{}', encode(sha256(convert_to('pr' || i, 'UTF8')), 'hex'),
       'succeeded', started_at, started_at + make_interval(secs => 60 + random() * 3600)
FROM t ORDER BY i;
DROP TABLE t;

-- 2 artifacts per processing run, 2 feature sets per artifact.
INSERT INTO artifacts (processing_run_id, dataset_version_id, artifact_type, uri, format, sha256, byte_size)
SELECT pr.processing_run_id, pr.dataset_version_id, 'anndata', 'syn/' || pr.processing_run_id || '/' || k, 'h5ad',
       encode(sha256(convert_to('a' || pr.processing_run_id || '/' || k, 'UTF8')), 'hex'), 1
FROM processing_runs pr CROSS JOIN generate_series(1, 2) k ORDER BY pr.processing_run_id, k;
INSERT INTO feature_sets (artifact_id, dataset_version_id, feature_family, version, definition, n_features)
SELECT a.artifact_id, a.dataset_version_id, f, 1, '{}', 100
FROM artifacts a CROSS JOIN unnest(ARRAY['expression', 'expression_spatial']) f ORDER BY a.artifact_id, f;

-- One exploratory experiment and one 5-fold grouped split per dataset version.
INSERT INTO experiments (name, dataset_version_id, task_definition)
SELECT 'syn-exp-' || i, i, 'SYNTHETIC' FROM generate_series(1, current_setting('bench.n_dv')::int) i;
INSERT INTO splits (experiment_id, dataset_version_id, strategy, n_folds, seed)
SELECT i, i, 'group_kfold', 5, 0 FROM generate_series(1, current_setting('bench.n_dv')::int) i;
INSERT INTO model_configs (family, config, config_hash)
SELECT 'model_' || i, '{}', encode(sha256(convert_to('mc' || i, 'UTF8')), 'hex') FROM generate_series(1, 10) i;
INSERT INTO metric_definitions VALUES ('roc_auc', true, 'Area under ROC'), ('log_loss', false, 'Cross-entropy');

CREATE TEMP TABLE t AS
SELECT i, timestamptz '2026-01-01 00:00+00' + make_interval(secs => CASE current_setting('bench.layout')
         WHEN 'ordered' THEN i * 6 ELSE (random() * current_setting('bench.n_eval')::int * 6)::int END) AS started_at
FROM generate_series(1, current_setting('bench.n_eval')::int) i;
INSERT INTO evaluation_runs (experiment_id, split_id, model_config_id, feature_set_id, dataset_version_id,
                             code_revision, environment, status, started_at, finished_at)
SELECT fs.dataset_version_id, fs.dataset_version_id, 1 + (t.i - 1) % 10, fs.feature_set_id, fs.dataset_version_id,
       lpad(to_hex(t.i), 7, '0'), '{}', 'succeeded', t.started_at, t.started_at + make_interval(secs => 5 + random() * 120)
FROM t JOIN feature_sets fs ON fs.feature_set_id = 1 + (t.i - 1) % (SELECT count(*) FROM feature_sets)
ORDER BY t.i;
DROP TABLE t;

-- 10 metrics per run: 2 metrics x 5 folds.
INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects)
SELECT er.evaluation_run_id, m, 'test', fold, random(), 1
FROM evaluation_runs er CROSS JOIN unnest(ARRAY['roc_auc', 'log_loss']) m CROSS JOIN generate_series(0, 4) fold
ORDER BY er.evaluation_run_id, m, fold;

-- Import jobs: 1 in bench.live_every stays 'running' (stale-job candidates), the rest succeeded.
INSERT INTO import_jobs (dataset_id, idempotency_key, status, dataset_version_id, requested_at, started_at, finished_at)
SELECT 1, 'k' || i,
       CASE WHEN i % current_setting('bench.live_every')::int = 0 THEN 'running' ELSE 'succeeded' END,
       CASE WHEN i % current_setting('bench.live_every')::int = 0 THEN NULL ELSE 1 + i % current_setting('bench.n_dv')::int END,
       ts, ts, CASE WHEN i % current_setting('bench.live_every')::int = 0 THEN NULL ELSE ts + interval '5 minutes' END
FROM (SELECT i, timestamptz '2026-01-01 00:00+00' + make_interval(mins => i) AS ts
      FROM generate_series(1, current_setting('bench.n_jobs')::int) i) j;
