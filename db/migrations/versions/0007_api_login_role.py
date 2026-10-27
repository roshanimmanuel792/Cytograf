"""Login role for the HTTP API: inherits the read-only reader role and nothing else (decision D17).

The API runs only named, parameterized queries, so the RESET ROLE escape that forced 0005 cannot happen through it.
It still gets its own login role so that a bug in the API (or an injection) cannot write: the login itself is read-only,
with no SET ROLE step to get wrong.

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

UPGRADE = """
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'omnievidence_api') THEN
    CREATE ROLE omnievidence_api LOGIN;
  END IF;
END $$;
GRANT omnievidence_reader TO omnievidence_api WITH INHERIT TRUE, SET FALSE;
ALTER ROLE omnievidence_api SET default_transaction_read_only = on;
"""
# Role and membership are cluster-wide and other databases may rely on them, so downgrade keeps both (as 0005 does).
DOWNGRADE = "SELECT 1;"


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
