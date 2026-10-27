"""Query console: runs only as the least-privilege roles, and committed writes show up in the live stats."""
from omnievidence.console import named_queries, run, stats


def test_reader_reads_but_cannot_write(db_url):
    ok = run("SELECT count(*) AS n FROM subjects", "reader", db_url)
    assert ok["columns"] == ["n"] and ok["rows"] == [[8]]
    denied = run("INSERT INTO data_sources (name, base_url) VALUES ('console-reader', 'https://example.org')", "reader", db_url)
    assert denied["sqlstate"] == "25006"  # read_only_sql_transaction


def test_app_write_commits_and_appears_in_stats(db_url):
    before = {t["name"]: t["rows"] for t in stats(db_url)["tables"]}["data_sources"]
    out = run("INSERT INTO data_sources (name, base_url) VALUES ('console-app', 'https://example.org')", "app", db_url)
    assert out["status"] == "INSERT 0 1"
    assert {t["name"]: t["rows"] for t in stats(db_url)["tables"]}["data_sources"] == before + 1
    assert run("DELETE FROM data_sources WHERE name = 'console-app'", "app", db_url)["sqlstate"] == "42501"


def test_rejects_unknown_role_and_reports_sql_errors(db_url):
    assert "unknown role" in run("SELECT 1", "postgres", db_url)["error"]
    assert run("SELEC 1", "reader", db_url)["sqlstate"] == "42601"


def test_examples_are_parameter_free_named_queries():
    names = [q["name"] for q in named_queries()]
    assert "q14_registry_overview" in names and "q03_metric_lineage" not in names


def test_typed_sql_cannot_escape_to_superuser(db_url):
    """RESET ROLE inside a DO block must land on the powerless login role, not on postgres (migration 0005)."""
    out = run("DO $$ BEGIN RESET ROLE; CREATE TABLE console_escape (x int); END $$", "app", db_url)
    assert out["sqlstate"] == "42501", out
    assert run("SET ROLE postgres", "app", db_url)["sqlstate"] == "42501"
