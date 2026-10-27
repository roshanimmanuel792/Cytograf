"""Least-privilege review (M9): read-only reader role, column-level lifecycle UPDATE, no PUBLIC EXECUTE on trigger functions.

Revision ID: 0004
Revises: 0003
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

UPGRADE = """
-- Read paths (site export, future API) get a role that cannot write anything.
-- Roles are cluster-wide, so create it only once; downgrade leaves it in place (as 0001 does for the app role).
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'omnievidence_reader') THEN
    CREATE ROLE omnievidence_reader NOLOGIN;
  END IF;
END $$;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO omnievidence_reader;

-- The app role could UPDATE any column of a non-terminal run (e.g. config_hash, feature_set_id), rewriting provenance
-- before completion. It may now update only the lifecycle columns its state machine needs.
REVOKE UPDATE ON import_jobs, processing_runs, evaluation_runs FROM omnievidence_app;
GRANT UPDATE (status, started_at, finished_at, error_summary, dataset_version_id) ON import_jobs TO omnievidence_app;
GRANT UPDATE (status, started_at, finished_at, error_summary, log_ref) ON processing_runs TO omnievidence_app;
GRANT UPDATE (status, started_at, finished_at, error_summary) ON evaluation_runs TO omnievidence_app;

-- Functions are executable by PUBLIC by default. Triggers fire regardless of EXECUTE, so nobody needs to call these.
REVOKE EXECUTE ON FUNCTION audit_status(), enforce_status_transition() FROM PUBLIC;
"""

DOWNGRADE = """
GRANT EXECUTE ON FUNCTION audit_status(), enforce_status_transition() TO PUBLIC;
REVOKE UPDATE ON import_jobs, processing_runs, evaluation_runs FROM omnievidence_app;
GRANT UPDATE ON import_jobs, processing_runs, evaluation_runs TO omnievidence_app;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM omnievidence_reader;
"""


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
