"""M9: dump the test database, restore it into a disposable database, and prove the copy is complete and still enforced."""
import psycopg
import pytest

from omnievidence.backup import dump, fingerprint, restore
from omnievidence.db import fresh_database, query


@pytest.fixture(scope="module")
def restored(db_url, tmp_path_factory):
    path = tmp_path_factory.mktemp("backup") / "omnievidence.dump"
    dump(db_url, path)
    url = fresh_database("omnievidence_restore_test")
    restore(path, url)
    return url


def test_every_table_restored_identically(db_url, restored):
    src, dst = fingerprint(db_url), fingerprint(restored)
    assert len(src) == 28  # 27 tables + alembic_version
    assert src == dst
    assert dst["public.subjects"][0] == 8  # real GSE301720 fixture is non-empty, so the md5s are meaningful


def test_restored_copy_still_enforces_rules(restored):
    with psycopg.connect(restored) as c:
        # identity sequences continue after the restored rows instead of colliding with them
        c.execute("INSERT INTO data_sources (name, base_url) VALUES ('restore-probe', 'https://example.org')")
        # triggers came back: a succeeded job cannot go back to running
        job = c.execute("SELECT import_job_id FROM import_jobs WHERE status = 'succeeded' LIMIT 1").fetchone()
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute("UPDATE import_jobs SET status = 'running' WHERE import_job_id = %s", job)
        c.rollback()
        # grants came back: the app role can read but not delete
        assert c.execute("SELECT has_table_privilege('omnievidence_app', 'metrics', 'SELECT'), "
                         "has_table_privilege('omnievidence_app', 'metrics', 'DELETE')").fetchone() == (True, False)


def test_manifests_identical_after_restore(db_url, restored):
    """Q18 uses natural keys only, so a run's manifest hash survives a dump/restore."""
    def hashes(url):
        with psycopg.connect(url) as c:
            ids = [r[0] for r in c.execute("SELECT evaluation_run_id FROM evaluation_runs ORDER BY 1").fetchall()]
            return [c.execute(query("q18_reproducibility_manifest"), {"evaluation_run_id": i}).fetchone()[2] for i in ids]
    assert hashes(db_url) == hashes(restored) != []


def test_dump_carries_project_roles_without_passwords(db_url, tmp_path):
    """Roles are cluster-wide, so pg_dump omits them; the roles file lets a restore work on a new cluster (D14)."""
    dump(db_url, tmp_path / "x.dump")
    sql = (tmp_path / "x.dump.roles.sql").read_text(encoding="utf-8")
    for role in ("omnievidence_app", "omnievidence_reader", "omnievidence_console", "omnievidence_api"):
        assert f"CREATE ROLE {role};" in sql
    assert "PASSWORD" not in sql.upper() and "GRANTED BY" not in sql
    assert all("omnievidence_" in line for line in sql.splitlines())
