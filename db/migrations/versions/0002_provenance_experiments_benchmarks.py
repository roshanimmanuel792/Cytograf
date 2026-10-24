"""Provenance, experiments, metrics and benchmark records (data dictionary sections C-E).

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UPGRADE = r"""
-- ---------- provenance ----------
CREATE TABLE pipeline_versions (
  pipeline_version_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  pipeline_name       text NOT NULL,
  version             text NOT NULL,
  code_revision       text NOT NULL CHECK (code_revision ~ '^[0-9a-f]{7,40}$'),
  environment         jsonb NOT NULL,
  UNIQUE (pipeline_name, version)
);

CREATE TABLE processing_runs (
  processing_run_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  pipeline_version_id bigint NOT NULL REFERENCES pipeline_versions ON DELETE RESTRICT,
  dataset_version_id  bigint NOT NULL REFERENCES dataset_versions ON DELETE RESTRICT,
  config              jsonb NOT NULL,
  config_hash         text NOT NULL CHECK (config_hash ~ '^[0-9a-f]{64}$'),
  status              text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','running','succeeded','failed')),
  requested_at        timestamptz NOT NULL DEFAULT now(),
  started_at          timestamptz,
  finished_at         timestamptz,
  log_ref             text,
  error_summary       text,
  CHECK ((status = 'pending') = (started_at IS NULL)),
  CHECK ((status IN ('succeeded','failed')) = (finished_at IS NOT NULL)),
  CHECK (status <> 'failed' OR error_summary IS NOT NULL),
  CHECK (finished_at >= started_at),
  UNIQUE (processing_run_id, dataset_version_id)
);

CREATE TABLE artifacts (
  artifact_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  processing_run_id  bigint NOT NULL,
  dataset_version_id bigint NOT NULL,
  artifact_type      text NOT NULL,
  uri                text NOT NULL,
  format             text NOT NULL,
  sha256             text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  byte_size          bigint NOT NULL CHECK (byte_size >= 0),
  created_at         timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (processing_run_id, dataset_version_id) REFERENCES processing_runs (processing_run_id, dataset_version_id) ON DELETE RESTRICT,
  UNIQUE (processing_run_id, uri),
  UNIQUE (artifact_id, dataset_version_id)
);

CREATE TABLE feature_sets (
  feature_set_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  artifact_id        bigint NOT NULL,
  dataset_version_id bigint NOT NULL,
  feature_family     text NOT NULL CHECK (feature_family IN ('expression','expression_spatial')),
  version            integer NOT NULL CHECK (version >= 1),
  definition         jsonb NOT NULL,
  n_features         integer NOT NULL CHECK (n_features > 0),
  FOREIGN KEY (artifact_id, dataset_version_id) REFERENCES artifacts (artifact_id, dataset_version_id) ON DELETE RESTRICT,
  UNIQUE (artifact_id, feature_family, version),
  UNIQUE (feature_set_id, dataset_version_id)
);

-- ---------- experiments ----------
CREATE TABLE experiments (
  experiment_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name                text NOT NULL UNIQUE,
  dataset_version_id  bigint NOT NULL REFERENCES dataset_versions ON DELETE RESTRICT,
  label_definition_id bigint,               -- NULL = exploratory (no target)
  task_definition     text NOT NULL,
  created_at          timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY (label_definition_id, dataset_version_id) REFERENCES label_definitions (label_definition_id, dataset_version_id) ON DELETE RESTRICT,
  UNIQUE (experiment_id, dataset_version_id)
);

CREATE TABLE splits (
  split_id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  experiment_id      bigint NOT NULL,
  dataset_version_id bigint NOT NULL,
  strategy           text NOT NULL CHECK (strategy IN ('leave_one_subject_out','group_kfold')),
  n_folds            integer NOT NULL CHECK (n_folds >= 2),
  seed               integer,
  config             jsonb NOT NULL DEFAULT '{}',
  FOREIGN KEY (experiment_id, dataset_version_id) REFERENCES experiments (experiment_id, dataset_version_id) ON DELETE RESTRICT,
  UNIQUE (split_id, dataset_version_id),
  UNIQUE (split_id, experiment_id)
);

CREATE TABLE split_assignments (
  split_id           bigint NOT NULL,
  dataset_version_id bigint NOT NULL,
  fold               integer NOT NULL CHECK (fold >= 0),
  subject_id         bigint NOT NULL,
  partition          text NOT NULL CHECK (partition IN ('train','validation','test')),
  PRIMARY KEY (split_id, fold, subject_id),                 -- one partition per subject per fold
  FOREIGN KEY (split_id, dataset_version_id) REFERENCES splits (split_id, dataset_version_id) ON DELETE RESTRICT,
  FOREIGN KEY (subject_id, dataset_version_id) REFERENCES subjects (subject_id, dataset_version_id) ON DELETE RESTRICT
);
-- Each subject is held out for testing at most once per split.
CREATE UNIQUE INDEX split_assignments_test_once ON split_assignments (split_id, subject_id) WHERE partition = 'test';

CREATE TABLE model_configs (
  model_config_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  family          text NOT NULL,
  config          jsonb NOT NULL,
  config_hash     text NOT NULL UNIQUE CHECK (config_hash ~ '^[0-9a-f]{64}$')
);

CREATE TABLE evaluation_runs (
  evaluation_run_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  experiment_id      bigint NOT NULL,
  split_id           bigint NOT NULL,
  model_config_id    bigint NOT NULL REFERENCES model_configs ON DELETE RESTRICT,
  feature_set_id     bigint NOT NULL,
  dataset_version_id bigint NOT NULL,
  code_revision      text NOT NULL CHECK (code_revision ~ '^[0-9a-f]{7,40}$'),
  environment        jsonb NOT NULL,
  status             text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','running','succeeded','failed')),
  requested_at       timestamptz NOT NULL DEFAULT now(),
  started_at         timestamptz,
  finished_at        timestamptz,
  error_summary      text,
  FOREIGN KEY (experiment_id, dataset_version_id) REFERENCES experiments (experiment_id, dataset_version_id) ON DELETE RESTRICT,
  FOREIGN KEY (split_id, experiment_id) REFERENCES splits (split_id, experiment_id) ON DELETE RESTRICT,
  FOREIGN KEY (feature_set_id, dataset_version_id) REFERENCES feature_sets (feature_set_id, dataset_version_id) ON DELETE RESTRICT,
  CHECK ((status = 'pending') = (started_at IS NULL)),
  CHECK ((status IN ('succeeded','failed')) = (finished_at IS NOT NULL)),
  CHECK (status <> 'failed' OR error_summary IS NOT NULL),
  CHECK (finished_at >= started_at)
);
CREATE UNIQUE INDEX evaluation_runs_one_live ON evaluation_runs (split_id, model_config_id, feature_set_id, code_revision) WHERE status <> 'failed';

CREATE TABLE metric_definitions (
  metric_name      text PRIMARY KEY,
  higher_is_better boolean NOT NULL,
  description      text NOT NULL
);

CREATE TABLE metrics (
  metric_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  evaluation_run_id bigint NOT NULL REFERENCES evaluation_runs ON DELETE RESTRICT,
  metric_name       text NOT NULL REFERENCES metric_definitions ON DELETE RESTRICT,
  partition         text NOT NULL CHECK (partition IN ('train','validation','test')),
  fold              integer CHECK (fold >= 0),            -- NULL = aggregate over folds
  value             double precision NOT NULL CHECK (value > '-Infinity' AND value < 'Infinity'),  -- also rejects NaN
  ci_low            double precision,
  ci_high           double precision,
  ci_method         text,
  n_subjects        integer NOT NULL CHECK (n_subjects >= 1),
  n_observations    integer CHECK (n_observations >= n_subjects),
  UNIQUE NULLS NOT DISTINCT (evaluation_run_id, metric_name, partition, fold),
  CHECK ((ci_low IS NULL) = (ci_high IS NULL)),
  CHECK (ci_low IS NULL OR (ci_low <= value AND value <= ci_high AND ci_method IS NOT NULL))
);

-- ---------- benchmarks ----------
CREATE TABLE benchmark_scenarios (
  benchmark_scenario_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name        text NOT NULL,
  version     integer NOT NULL CHECK (version >= 1),
  workload_id text NOT NULL,
  question    text NOT NULL,
  UNIQUE (name, version)
);

CREATE TABLE benchmark_runs (
  benchmark_run_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  benchmark_scenario_id bigint NOT NULL REFERENCES benchmark_scenarios ON DELETE RESTRICT,
  scale_profile   text NOT NULL,
  is_synthetic    boolean NOT NULL,
  generator_seed  integer,
  schema_revision text NOT NULL,
  pg_version      text NOT NULL,
  environment     jsonb NOT NULL,
  cache_protocol  text NOT NULL,
  warmup_count    integer NOT NULL CHECK (warmup_count >= 0),
  repetitions     integer NOT NULL CHECK (repetitions >= 1),
  started_at      timestamptz NOT NULL DEFAULT now(),
  CHECK (NOT is_synthetic OR generator_seed IS NOT NULL)
);

CREATE TABLE benchmark_plans (
  benchmark_run_id bigint NOT NULL REFERENCES benchmark_runs ON DELETE CASCADE,
  variant          text NOT NULL,
  index_ddl        text,
  plan             jsonb NOT NULL,         -- EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
  result_checksum  text NOT NULL,          -- md5 of the ordered result set, for correctness comparison
  PRIMARY KEY (benchmark_run_id, variant)
);

CREATE TABLE benchmark_measurements (
  benchmark_run_id   bigint NOT NULL,
  variant            text NOT NULL,
  repetition         integer NOT NULL CHECK (repetition >= 1),
  elapsed_ms         double precision NOT NULL CHECK (elapsed_ms >= 0),
  rows_returned      bigint NOT NULL CHECK (rows_returned >= 0),
  shared_hit_blocks  bigint,
  shared_read_blocks bigint,
  correctness_passed boolean NOT NULL,
  PRIMARY KEY (benchmark_run_id, variant, repetition),
  FOREIGN KEY (benchmark_run_id, variant) REFERENCES benchmark_plans ON DELETE CASCADE
);

-- ---------- triggers (functions from 0001) ----------
CREATE TRIGGER processing_runs_transition BEFORE UPDATE ON processing_runs FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();
CREATE TRIGGER evaluation_runs_transition BEFORE UPDATE ON evaluation_runs FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();
CREATE TRIGGER processing_runs_audit AFTER INSERT OR UPDATE OF status ON processing_runs FOR EACH ROW EXECUTE FUNCTION audit_status('processing_run_id');
CREATE TRIGGER evaluation_runs_audit AFTER INSERT OR UPDATE OF status ON evaluation_runs FOR EACH ROW EXECUTE FUNCTION audit_status('evaluation_run_id');

-- ---------- grants: append-only except run status transitions ----------
GRANT SELECT, INSERT ON pipeline_versions, processing_runs, artifacts, feature_sets, experiments, splits, split_assignments, model_configs, evaluation_runs, metric_definitions, metrics, benchmark_scenarios, benchmark_runs, benchmark_plans, benchmark_measurements TO omnievidence_app;
GRANT UPDATE ON processing_runs, evaluation_runs TO omnievidence_app;
"""

DOWNGRADE = """
DROP TABLE benchmark_measurements, benchmark_plans, benchmark_runs, benchmark_scenarios, metrics, metric_definitions, evaluation_runs, model_configs, split_assignments, splits, experiments, feature_sets, artifacts, processing_runs, pipeline_versions;
"""


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
