"""Every case must be rejected by the database itself with the expected SQLSTATE (design review D2-D6)."""
import psycopg
import pytest

V2_WITH_LABEL = """
INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'v2', repeat('e', 64));
INSERT INTO label_definitions (dataset_version_id, name, granularity, source_field)
  SELECT dataset_version_id, 'response status', 'subject', 'x' FROM dataset_versions WHERE version_label = 'v2';
"""

CASES = [
    ("duplicate content checksum (W1)",
     "INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) "
     "SELECT 1, 'dup', content_checksum FROM dataset_versions WHERE dataset_version_id = 1", "23505"),
    ("duplicate version label",
     "INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'v1-small-files', repeat('d', 64))",
     "23505"),
    ("malformed checksum",
     "INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'bad', 'XYZ')", "23514"),
    ("path traversal in relative_path",
     "INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) "
     "VALUES (1, '../etc/passwd', 'other', 'x', repeat('a', 64), 1)", "23514"),
    ("duplicate path within a version",
     "INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) "
     "SELECT 1, relative_path, role, format, sha256, byte_size FROM dataset_files LIMIT 1", "23505"),
    ("second live job for the same idempotency key",
     "INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'GSE301720@small-files')", "23505"),
    ("terminal job cannot change",
     "UPDATE import_jobs SET status = 'running' WHERE import_job_id = 1", "23514"),
    ("illegal transition pending -> succeeded",
     "INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'jump');"
     "UPDATE import_jobs SET status = 'succeeded', started_at = now(), finished_at = now(), dataset_version_id = 1 "
     "WHERE idempotency_key = 'jump'", "23514"),
    ("succeeded without a dataset version",
     "INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'nover');"
     "UPDATE import_jobs SET status = 'running', started_at = now() WHERE idempotency_key = 'nover';"
     "UPDATE import_jobs SET status = 'succeeded', finished_at = now() WHERE idempotency_key = 'nover'", "23514"),
    ("failed without an error summary",
     "INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'noerr');"
     "UPDATE import_jobs SET status = 'running', started_at = now() WHERE idempotency_key = 'noerr';"
     "UPDATE import_jobs SET status = 'failed', finished_at = now() WHERE idempotency_key = 'noerr'", "23514"),
    ("job points at a version of another dataset (composite FK)",
     "INSERT INTO datasets (source_id, accession, title) VALUES (1, 'OTHER', 't');"
     "INSERT INTO import_jobs (dataset_id, idempotency_key, status, dataset_version_id, started_at, finished_at) "
     "SELECT dataset_id, 'x-ds', 'succeeded', 1, now(), now() FROM datasets WHERE accession = 'OTHER'", "23503"),
    ("label value outside the vocabulary",
     "UPDATE subject_labels SET value = 'Maybe' WHERE subject_id = 1", "23503"),
    ("label definition from another dataset version (composite FK)",
     V2_WITH_LABEL + "INSERT INTO subject_labels SELECT 1, label_definition_id, 1, 'Responder' "
     "FROM label_definitions WHERE source_field = 'x'", "23503"),
    ("sample without tissue site",
     "INSERT INTO samples (subject_id, sample_key, tissue_site) VALUES (1, 'S-null', NULL)", "23502"),
    ("negative spot count",
     "UPDATE tissue_sections SET n_spots_in_tissue = -1 WHERE section_id = 1", "23514"),
    ("delete a provenance parent (RESTRICT)",
     "DELETE FROM dataset_versions WHERE dataset_version_id = 1", "23001"),
]


@pytest.mark.parametrize("label,stmt,sqlstate", CASES, ids=[c[0] for c in CASES])
def test_rejected(conn, label, stmt, sqlstate):
    with pytest.raises(psycopg.Error) as exc, conn.transaction():
        conn.execute(stmt)
    assert exc.value.sqlstate == sqlstate, exc.value


def test_failed_attempt_allows_retry_under_same_key(conn):
    """Failed attempts are kept for audit; a new attempt with the same key is then allowed."""
    conn.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'retry')")
    conn.execute("UPDATE import_jobs SET status = 'running', started_at = now() WHERE idempotency_key = 'retry'")
    conn.execute("UPDATE import_jobs SET status = 'failed', finished_at = now(), error_summary = 'boom' "
                 "WHERE idempotency_key = 'retry'")
    conn.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'retry')")
    assert conn.execute("SELECT count(*) FROM import_jobs WHERE idempotency_key = 'retry'").fetchone() == (2,)


def test_injected_failure_mid_registration_leaves_no_partial_version(conn):
    before = conn.execute("SELECT count(*) FROM dataset_versions").fetchone()
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute("INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) "
                     "VALUES (1, 'v3', repeat('b', 64))")
        conn.execute("INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) "
                     "SELECT dataset_version_id, 'ok.txt', 'other', 'x', repeat('c', 64), -1 "  # injected failure
                     "FROM dataset_versions WHERE version_label = 'v3'")
    assert conn.execute("SELECT count(*) FROM dataset_versions").fetchone() == before


class TestAppRole:
    @pytest.mark.parametrize("stmt", [
        "DELETE FROM dataset_files WHERE dataset_file_id = 1",
        "UPDATE subject_labels SET value = 'Non-Responder' WHERE subject_id = 1",
        "UPDATE dataset_versions SET version_label = 'x' WHERE dataset_version_id = 1",
        "INSERT INTO audit_events (actor, action, entity_table, entity_id) VALUES ('x', 'forged', 't', 1)",
    ])
    def test_denied(self, conn, stmt):
        conn.execute("SET ROLE omnievidence_app")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute(stmt)

    def test_app_transitions_are_audited_by_trigger(self, conn):
        conn.execute("SET ROLE omnievidence_app")
        job_id = conn.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'app') "
                              "RETURNING import_job_id").fetchone()[0]
        conn.execute("UPDATE import_jobs SET status = 'running', started_at = now() WHERE import_job_id = %s", [job_id])
        rows = conn.execute("SELECT actor, action, details ->> 'from' FROM audit_events "
                            "WHERE entity_table = 'import_jobs' AND entity_id = %s ORDER BY audit_event_id",
                            [job_id]).fetchall()
        actor = conn.execute("SELECT session_user").fetchone()[0]
        assert rows == [(actor, "status:pending", None), (actor, "status:running", "pending")]
