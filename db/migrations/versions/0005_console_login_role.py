"""Login role for the query console: may only become the reader or app role (decision D13 addendum).

SET ROLE is not a security boundary when the session user is a superuser: typed SQL can RESET ROLE (directly or inside
a DO block) and act as postgres. The console therefore logs in as omnievidence_console, which has no privileges of its
own (it inherits nothing), so RESET ROLE lands on a powerless role. It can SET ROLE only to the two roles granted below.

Revision ID: 0005
Revises: 0004
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

UPGRADE = """
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'omnievidence_console') THEN
    CREATE ROLE omnievidence_console LOGIN NOINHERIT;
  END IF;
END $$;
GRANT omnievidence_reader, omnievidence_app TO omnievidence_console WITH INHERIT FALSE, SET TRUE;
"""
# Role and membership are cluster-wide and other databases may rely on them, so downgrade keeps both (as 0001 and 0004 do).
DOWNGRADE = "SELECT 1;"


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
