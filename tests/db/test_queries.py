"""Expected-result tests for the named queries in db/queries/ (see docs/sql-catalogue.md).

Real-metadata expectations come from docs/dataset-audit.md. Rows added inside a test are SYNTHETIC and rolled back.
"""
from conftest import query

V1_CHECKSUM = "9763a9f6901090bdff126a1859674eea3293f9a63755f2fcd2ab181f50aeae40"


def test_q01_reregistering_same_content_returns_existing_version(conn):
    before = conn.execute("SELECT count(*) FROM dataset_versions").fetchone()
    row = conn.execute(query("q01_register_version"),
                       {"dataset_id": 1, "version_label": "again", "content_checksum": V1_CHECKSUM}).fetchone()
    assert row == (1, False)
    assert conn.execute("SELECT count(*) FROM dataset_versions").fetchone() == before


def test_q01_new_content_creates_version(conn):
    row = conn.execute(query("q01_register_version"),
                       {"dataset_id": 1, "version_label": "new", "content_checksum": "f" * 64}).fetchone()
    assert row[1] is True and row[0] != 1


def test_q01b_manifest_checksum_recomputed_in_sql(conn):
    assert conn.execute(query("q01b_verify_manifest"), {"dataset_version_id": 1}).fetchone() == (1, True, 25, 738_556)


def test_q02_latest_attempt_per_key(conn):
    conn.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'failing-request')")
    conn.execute("UPDATE import_jobs SET status = 'running', started_at = now() WHERE idempotency_key = 'failing-request'")
    conn.execute("UPDATE import_jobs SET status = 'failed', finished_at = now(), error_summary = 'SYNTHETIC' "
                 "WHERE idempotency_key = 'failing-request'")
    rows = conn.execute(query("q02_import_status"), {"accession": "GSE301720"}).fetchall()
    assert [(r[0], r[1], r[2], r[5]) for r in rows] == [
        ("GSE301720@small-files", "succeeded", 1, None),
        ("failing-request", "failed", None, "SYNTHETIC"),
    ]


def test_q05_cohort_summary_matches_audit(conn):
    rows = conn.execute(query("q05_cohort_summary"),
                        {"dataset_version_id": 1, "label_name": "response status"}).fetchall()
    # (label, site, subjects, samples, sections, spots, slide unknown)
    assert rows == [
        ("Non-Responder", "Oral Cavity", 1, 1, 1, 2608, 1),
        ("Non-Responder", "Oropharynx", 3, 3, 3, 8065, 3),
        ("Non-Responder", "(all)", 4, 4, 4, 10673, 4),
        ("Responder", "Nasal Cavity", 1, 1, 1, 2945, 1),
        ("Responder", "Oropharynx", 3, 3, 3, 5429, 3),
        ("Responder", "(all)", 4, 4, 4, 8374, 4),
        ("(all)", "(all)", 8, 8, 8, 19047, 8),
    ]


def test_q05_unlabelled_subject_is_missing_not_dropped(conn):
    conn.execute("INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1, 'P-SYNTHETIC')")
    conn.execute("INSERT INTO samples (subject_id, sample_key, tissue_site) "
                 "SELECT subject_id, 'X', 'Larynx' FROM subjects WHERE subject_key = 'P-SYNTHETIC'")
    rows = conn.execute(query("q05_cohort_summary"),
                        {"dataset_version_id": 1, "label_name": "response status"}).fetchall()
    assert ("(missing)", "Larynx", 1, 1, 0, None, 0) in rows
    assert rows[-1][:3] == ("(all)", "(all)", 9)


def test_q06_patient_level_comparison(conn):
    rows = conn.execute(query("q06_cohort_compare"),
                        {"dataset_version_id": 1, "label_name": "response status"}).fetchall()
    assert rows == [("Non-Responder", 4, 2607.0, 2511, 2948), ("Responder", 4, 1951.5, 1526, 2945)]


def test_q09_version_diff(conn):
    # SYNTHETIC v2: drop CK17-208, change one checksum, add a README.
    conn.execute("INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'v2', repeat('e', 64))")
    v2 = conn.execute("SELECT dataset_version_id FROM dataset_versions WHERE version_label = 'v2'").fetchone()[0]
    conn.execute("INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) "
                 "SELECT %(v2)s, relative_path, role, format, "
                 "CASE WHEN relative_path LIKE 'GSM9087747/%%barcodes%%' THEN repeat('0', 64) ELSE sha256 END, byte_size "
                 "FROM dataset_files WHERE dataset_version_id = 1 AND relative_path NOT LIKE 'GSM9087754/%%'", {"v2": v2})
    conn.execute("INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) "
                 "VALUES (%s, 'README.txt', 'other', 'text', repeat('1', 64), 10)", [v2])
    rows = conn.execute(query("q09_version_diff"), {"from_version": 1, "to_version": v2}).fetchall()
    assert rows == [
        ("README.txt", "added"),
        ("GSM9087747/GSM9087747_CK17-5_barcodes.tsv.gz", "changed"),
        ("GSM9087754/GSM9087754_CK17-208_barcodes.tsv.gz", "removed"),
        ("GSM9087754/GSM9087754_CK17-208_scalefactors_json.json.gz", "removed"),
        ("GSM9087754/GSM9087754_CK17-208_tissue_positions_list.csv.gz", "removed"),
    ]


def test_q11_audit_history_of_fixture_import(conn):
    rows = conn.execute(query("q11_audit_history"), {"entity_table": "import_jobs", "entity_id": 1}).fetchall()
    assert [(r[1], r[2]) for r in rows] == [
        ("status:pending", None), ("status:running", "pending"), ("status:succeeded", "running")]
    assert rows[0][3] is None and all(r[3].total_seconds() >= 0 for r in rows[1:])
