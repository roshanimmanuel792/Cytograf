"""Audit inserts into registry, scientific and provenance tables; record the effective role on every audit row.

Until now only status changes of import_jobs/processing_runs/evaluation_runs were audited, so who registered a dataset,
a label or a metric, and when, was not recorded. One STATEMENT-level trigger per table (transition table new_rows)
writes one audit row per INSERT statement: a bulk insert of 10^6 metrics is one row with its count and id range, not
10^6 rows. Statements that insert nothing (ON CONFLICT DO NOTHING on a re-run) write nothing.

Revision ID: 0006
Revises: 0005
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# Run/job tables are already audited per row by audit_status() (their INSERT is the 'status:pending' event).
# Benchmark tables hold SYNTHETIC measurements, not provenance; audit_events is not audited by itself.
TABLES = ("data_sources datasets dataset_versions dataset_files subjects samples tissue_sections label_definitions "
          "label_values subject_labels pipeline_versions artifacts feature_sets experiments splits split_assignments "
          "model_configs metric_definitions metrics").split()

UPGRADE = r"""
-- A batch insert is not one entity: entity_id is set for single-row inserts and status events, NULL for batches.
ALTER TABLE audit_events ALTER COLUMN entity_id DROP NOT NULL,
  ADD CONSTRAINT audit_events_entity_id_check CHECK (entity_id IS NOT NULL OR action = 'insert');

-- current_setting('role') is the role chosen by SET ROLE ('none' if none); session_user stays the login user.
-- Inside SECURITY DEFINER current_user is the owner, so it cannot be used for this.
CREATE OR REPLACE FUNCTION audit_status() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
    INSERT INTO audit_events (actor, action, entity_table, entity_id, details)
    VALUES (session_user, 'status:' || NEW.status, TG_TABLE_NAME,
            (to_jsonb(NEW) ->> TG_ARGV[0])::bigint,
            jsonb_build_object('from', CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END, 'role', current_setting('role')));
  END IF;
  RETURN NULL;
END $$;

-- TG_ARGV[0], if given, names the table's single-column bigint PK; link tables with composite keys pass nothing.
CREATE FUNCTION audit_insert() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE n bigint; first_id bigint; last_id bigint;
BEGIN
  IF TG_NARGS = 1 THEN
    EXECUTE format('SELECT count(*), min(%1$I), max(%1$I) FROM new_rows', TG_ARGV[0]) INTO n, first_id, last_id;
  ELSE
    SELECT count(*) INTO n FROM new_rows;
  END IF;
  IF n > 0 THEN
    INSERT INTO audit_events (actor, action, entity_table, entity_id, details)
    VALUES (session_user, 'insert', TG_TABLE_NAME, CASE WHEN n = 1 THEN first_id END,
            jsonb_strip_nulls(jsonb_build_object('rows', n, 'first_id', first_id, 'last_id', last_id,
                                                 'role', current_setting('role'))));
  END IF;
  RETURN NULL;
END $$;
REVOKE EXECUTE ON FUNCTION audit_insert() FROM PUBLIC;

DO $$
DECLARE t text; pk text;
BEGIN
  FOREACH t IN ARRAY string_to_array('{tables}', ' ') LOOP
    SELECT a.attname INTO pk FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = i.indkey[0]
    WHERE i.indrelid = t::regclass AND i.indisprimary AND i.indnkeyatts = 1 AND a.atttypid = 'bigint'::regtype;
    EXECUTE format('CREATE TRIGGER %I AFTER INSERT ON %I REFERENCING NEW TABLE AS new_rows FOR EACH STATEMENT '
                   'EXECUTE FUNCTION audit_insert(%s)', t || '_audit_insert', t, coalesce(quote_literal(pk), ''));
    pk := NULL;
  END LOOP;
END $$;
""".replace("{tables}", " ".join(TABLES))

DOWNGRADE = r"""
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY string_to_array('{tables}', ' ') LOOP
    EXECUTE format('DROP TRIGGER %I ON %I', t || '_audit_insert', t);
  END LOOP;
END $$;
DROP FUNCTION audit_insert();
CREATE OR REPLACE FUNCTION audit_status() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF TG_OP = 'INSERT' OR NEW.status IS DISTINCT FROM OLD.status THEN
    INSERT INTO audit_events (actor, action, entity_table, entity_id, details)
    VALUES (session_user, 'status:' || NEW.status, TG_TABLE_NAME,
            (to_jsonb(NEW) ->> TG_ARGV[0])::bigint,
            jsonb_build_object('from', CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END));
  END IF;
  RETURN NULL;
END $$;
-- Restoring NOT NULL requires removing the batch rows this revision introduced (dev/test downgrade only).
DELETE FROM audit_events WHERE action = 'insert';
ALTER TABLE audit_events DROP CONSTRAINT audit_events_entity_id_check, ALTER COLUMN entity_id SET NOT NULL;
""".replace("{tables}", " ".join(TABLES))


def upgrade() -> None:
    op.get_bind().connection.driver_connection.execute(UPGRADE)


def downgrade() -> None:
    op.get_bind().connection.driver_connection.execute(DOWNGRADE)
