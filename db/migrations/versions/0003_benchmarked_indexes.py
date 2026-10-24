"""Indexes adopted from benchmarks B1, B3, B4 at profile M (benchmarks/reports/2026-10-24-index-benchmarks.md).

Revision ID: 0003
Revises: 0002
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

UPGRADE = """
-- B1 (W13 impact analysis): reverse-lineage joins; median 829 -> 301 ms at 10^5 runs / 10^6 metrics.
CREATE INDEX evaluation_runs_feature_set_id_idx ON evaluation_runs (feature_set_id);
CREATE INDEX evaluation_runs_experiment_id_idx ON evaluation_runs (experiment_id);
CREATE INDEX processing_runs_dataset_version_id_idx ON processing_runs (dataset_version_id);
-- B3 (W6 stale jobs): partial index matches the full (status, started_at) B-tree at 1% of its size.
CREATE INDEX import_jobs_live_started_at_idx ON import_jobs (started_at) WHERE status IN ('pending', 'running');
-- B4 (W8 time windows): B-tree beat BRIN in both physical layouts; BRIN degraded 4x when rows were not time-ordered.
CREATE INDEX processing_runs_started_at_idx ON processing_runs (started_at);
CREATE INDEX evaluation_runs_started_at_idx ON evaluation_runs (started_at);
"""

DOWNGRADE = """
DROP INDEX evaluation_runs_feature_set_id_idx, evaluation_runs_experiment_id_idx, processing_runs_dataset_version_id_idx,
  import_jobs_live_started_at_idx, processing_runs_started_at_idx, evaluation_runs_started_at_idx;
"""


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
