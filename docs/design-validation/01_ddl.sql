-- Design-validation DDL sketch (NOT a migration). Mirrors docs/data-dictionary.md.
\set ON_ERROR_STOP on
SET client_min_messages = warning;

-- ---------- shared trigger functions ----------
-- Legal lifecycle: pending -> running -> succeeded | failed; terminal rows are immutable.
CREATE FUNCTION enforce_status_transition() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status IN ('succeeded', 'failed') THEN
    RAISE EXCEPTION '% row is terminal (%)', TG_TABLE_NAME, OLD.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> OLD.status AND (OLD.status, NEW.status) NOT IN
     (('pending', 'running'), ('running', 'succeeded'), ('running', 'failed')) THEN
    RAISE EXCEPTION 'illegal % transition % -> %', TG_TABLE_NAME, OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;

-- Writes one audit row per insert/status change; TG_ARGV[0] names the PK column.
-- SECURITY DEFINER: the app role cannot write audit rows directly, so it cannot forge them.
CREATE FUNCTION audit_status() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
    INSERT INTO audit_events (actor, action, entity_table, entity_id, details)
    VALUES (session_user, 'status:' || NEW.status, TG_TABLE_NAME,
            (to_jsonb(NEW) ->> TG_ARGV[0])::bigint,
            jsonb_build_object('from', CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END));
  END IF;
  RETURN NULL;
END $$;

-- ---------- audit ----------
CREATE TABLE audit_events (
  audit_event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_time     timestamptz NOT NULL DEFAULT clock_timestamp(),
  actor          text NOT NULL,
  action         text NOT NULL,
  entity_table   text NOT NULL,          -- deliberate polymorphic reference (non-critical, see design review)
  entity_id      bigint NOT NULL,
  correlation_id uuid,
  details        jsonb NOT NULL DEFAULT '{}'
);

-- ---------- registry ----------
CREATE TABLE data_sources (
  source_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name              text NOT NULL UNIQUE,
  base_url          text NOT NULL,
  terms_ref         text,
  terms_verified_on date,
  created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE datasets (
  dataset_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  source_id  bigint NOT NULL REFERENCES data_sources ON DELETE RESTRICT,
  accession  text NOT NULL,
  title      text NOT NULL,
  summary    text,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (source_id, accession)
);

CREATE TABLE dataset_versions (
  dataset_version_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dataset_id         bigint NOT NULL REFERENCES datasets ON DELETE RESTRICT,
  version_label      text NOT NULL,
  content_checksum   text NOT NULL CHECK (content_checksum ~ '^[0-9a-f]{64}$'),
  validation_summary jsonb NOT NULL DEFAULT '{}',
  registered_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (dataset_id, content_checksum),
  UNIQUE (dataset_id, version_label),
  UNIQUE (dataset_version_id, dataset_id)          -- target for import_jobs composite FK
);

CREATE TABLE dataset_files (
  dataset_file_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dataset_version_id bigint NOT NULL REFERENCES dataset_versions ON DELETE RESTRICT,
  relative_path      text NOT NULL CHECK (relative_path <> '' AND relative_path !~ '(^/|\\|(^|/)\.\.(/|$))'),
  role               text NOT NULL CHECK (role IN ('matrix','barcodes','features','positions','scalefactors','image','archive','other')),
  format             text NOT NULL,
  sha256             text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  byte_size          bigint NOT NULL CHECK (byte_size >= 0),
  UNIQUE (dataset_version_id, relative_path)
);

CREATE TABLE import_jobs (
  import_job_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dataset_id         bigint NOT NULL REFERENCES datasets ON DELETE RESTRICT,
  idempotency_key    text NOT NULL,
  status             text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','running','succeeded','failed')),
  dataset_version_id bigint,
  requested_at       timestamptz NOT NULL DEFAULT now(),
  started_at         timestamptz,
  finished_at        timestamptz,
  error_summary      text,
  FOREIGN KEY (dataset_version_id, dataset_id) REFERENCES dataset_versions (dataset_version_id, dataset_id) ON DELETE RESTRICT,
  CHECK ((status = 'pending') = (started_at IS NULL)),
  CHECK ((status IN ('succeeded','failed')) = (finished_at IS NOT NULL)),
  CHECK (status <> 'succeeded' OR dataset_version_id IS NOT NULL),
  CHECK (status <> 'failed' OR error_summary IS NOT NULL),
  CHECK (finished_at >= started_at)
);
-- Any number of failed attempts per request, at most one live or successful one.
CREATE UNIQUE INDEX import_jobs_one_live_per_key ON import_jobs (idempotency_key) WHERE status <> 'failed';

-- ---------- scientific metadata ----------
CREATE TABLE subjects (
  subject_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dataset_version_id bigint NOT NULL REFERENCES dataset_versions ON DELETE RESTRICT,
  subject_key        text NOT NULL,
  metadata           jsonb NOT NULL DEFAULT '{}',
  UNIQUE (dataset_version_id, subject_key),
  UNIQUE (subject_id, dataset_version_id)
);

CREATE TABLE samples (
  sample_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  subject_id       bigint NOT NULL REFERENCES subjects ON DELETE RESTRICT,
  sample_key       text NOT NULL,
  source_accession text,
  tissue_site      text NOT NULL,
  UNIQUE (subject_id, sample_key)
);

CREATE TABLE tissue_sections (
  section_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  sample_id         bigint NOT NULL REFERENCES samples ON DELETE RESTRICT,
  section_key       text NOT NULL,
  slide_key         text,                 -- NULL = unknown (GSE301720: not published)
  coordinate_system text NOT NULL,
  n_spots_in_tissue integer CHECK (n_spots_in_tissue >= 0),
  UNIQUE (sample_id, section_key)
);

CREATE TABLE label_definitions (
  label_definition_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dataset_version_id   bigint NOT NULL REFERENCES dataset_versions ON DELETE RESTRICT,
  name                 text NOT NULL,
  granularity          text NOT NULL CHECK (granularity = 'subject'),
  source_field         text NOT NULL,
  definition_text      text,
  definition_verified_on date,
  UNIQUE (dataset_version_id, name),
  UNIQUE (label_definition_id, dataset_version_id)
);

CREATE TABLE label_values (
  label_definition_id bigint NOT NULL REFERENCES label_definitions ON DELETE RESTRICT,
  value               text NOT NULL,
  PRIMARY KEY (label_definition_id, value)
);

CREATE TABLE subject_labels (
  subject_id          bigint NOT NULL,
  label_definition_id bigint NOT NULL,
  dataset_version_id  bigint NOT NULL,
  value               text NOT NULL,
  PRIMARY KEY (subject_id, label_definition_id),
  FOREIGN KEY (subject_id, dataset_version_id) REFERENCES subjects (subject_id, dataset_version_id) ON DELETE RESTRICT,
  FOREIGN KEY (label_definition_id, dataset_version_id) REFERENCES label_definitions (label_definition_id, dataset_version_id) ON DELETE RESTRICT,
  FOREIGN KEY (label_definition_id, value) REFERENCES label_values ON DELETE RESTRICT
);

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

-- ---------- triggers ----------
CREATE TRIGGER import_jobs_transition    BEFORE UPDATE ON import_jobs     FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();
CREATE TRIGGER processing_runs_transition BEFORE UPDATE ON processing_runs FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();
CREATE TRIGGER evaluation_runs_transition BEFORE UPDATE ON evaluation_runs FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();
CREATE TRIGGER import_jobs_audit     AFTER INSERT OR UPDATE OF status ON import_jobs     FOR EACH ROW EXECUTE FUNCTION audit_status('import_job_id');
CREATE TRIGGER processing_runs_audit AFTER INSERT OR UPDATE OF status ON processing_runs FOR EACH ROW EXECUTE FUNCTION audit_status('processing_run_id');
CREATE TRIGGER evaluation_runs_audit AFTER INSERT OR UPDATE OF status ON evaluation_runs FOR EACH ROW EXECUTE FUNCTION audit_status('evaluation_run_id');

-- ---------- roles (least privilege) ----------
CREATE ROLE omnievidence_app NOLOGIN;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO omnievidence_app;
GRANT UPDATE ON import_jobs, processing_runs, evaluation_runs TO omnievidence_app;   -- status transitions only
REVOKE INSERT ON audit_events FROM omnievidence_app;                                   -- written only by audit_status()
-- No UPDATE/DELETE anywhere else: versions, files, labels, metrics and audit rows are append-only for the app.
