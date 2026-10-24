"""Registry and scientific metadata (data dictionary sections A-B), audit, shared triggers, app role.

Revision ID: 0001
Revises:
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# Executed through psycopg directly (simple query protocol): multi-statement, and '%' in
# PL/pgSQL RAISE formats is not treated as a bind placeholder.
UPGRADE = r"""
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
CREATE FUNCTION audit_status() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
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
  entity_table   text NOT NULL,          -- deliberate polymorphic reference (non-critical, see design review D6)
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
  label_definition_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  dataset_version_id     bigint NOT NULL REFERENCES dataset_versions ON DELETE RESTRICT,
  name                   text NOT NULL,
  granularity            text NOT NULL CHECK (granularity = 'subject'),
  source_field           text NOT NULL,
  definition_text        text,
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

-- ---------- triggers ----------
CREATE TRIGGER import_jobs_transition BEFORE UPDATE ON import_jobs FOR EACH ROW EXECUTE FUNCTION enforce_status_transition();
CREATE TRIGGER import_jobs_audit AFTER INSERT OR UPDATE OF status ON import_jobs FOR EACH ROW EXECUTE FUNCTION audit_status('import_job_id');

-- ---------- least-privilege app role ----------
-- Roles are cluster-wide, so create it only once; downgrade leaves it in place.
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'omnievidence_app') THEN
    CREATE ROLE omnievidence_app NOLOGIN;
  END IF;
END $$;
GRANT SELECT, INSERT ON data_sources, datasets, dataset_versions, dataset_files, import_jobs,
  subjects, samples, tissue_sections, label_definitions, label_values, subject_labels TO omnievidence_app;
GRANT UPDATE ON import_jobs TO omnievidence_app;          -- status transitions only
GRANT SELECT ON audit_events TO omnievidence_app;         -- no INSERT: written only by audit_status()
"""

DOWNGRADE = """
DROP TABLE subject_labels, label_values, label_definitions, tissue_sections, samples, subjects,
  import_jobs, dataset_files, dataset_versions, datasets, data_sources, audit_events;
DROP FUNCTION audit_status(), enforce_status_transition();
"""


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
