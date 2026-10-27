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


def test_site_files_are_served_only_from_dist(tmp_path, monkeypatch):
    """The website is served from site/dist; no URL may reach a file outside it (path traversal, absolute paths)."""
    from omnievidence import console
    dist = tmp_path / "dist"
    (dist / "registry").mkdir(parents=True)
    (dist / "index.html").write_text("home", encoding="utf-8")
    (dist / "registry" / "index.html").write_text("registry", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside", encoding="utf-8")
    monkeypatch.setattr(console, "SITE_DIST", dist)
    assert console.site_file("/") == dist / "index.html"
    assert console.site_file("/registry") == dist / "registry" / "index.html"
    assert console.site_file("/missing") is None
    for hostile in ("/../secret.txt", "/registry/../../secret.txt", "//" + str(tmp_path / "secret.txt")):
        assert console.site_file(hostile) is None, hostile


def test_console_page_is_served_at_console_path():
    import threading
    from http.server import ThreadingHTTPServer
    from urllib.request import urlopen
    from omnievidence import console
    server = ThreadingHTTPServer(("127.0.0.1", 0), console.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        with urlopen(f"http://127.0.0.1:{port}/console") as r:
            assert r.status == 200 and b"<title>Console" in r.read()
    finally:
        server.shutdown()
