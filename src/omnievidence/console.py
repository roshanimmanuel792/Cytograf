"""OmniEvidence app on one local server, http://127.0.0.1:8765 (localhost only).

  /            the website (site/dist, built by `npm --prefix site run build`)
  /console     the live query console and visualizer
  /api/...     JSON the console uses

Runs SQL as one of the two least-privilege roles, never as the superuser:
  reader : READ ONLY transaction (omnievidence_reader, migration 0004)
  app    : the writer role (omnievidence_app): INSERT and lifecycle UPDATE only, no DELETE; committed on success
Every statement has a 5 s timeout. The page polls /api/stats every 2 s, so row counts and audit events update live
after a write. Usage: uv run python -m omnievidence.console [port]
"""
import json
import sys
import time
import webbrowser
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import psycopg

from omnievidence.db import DATABASE_URL, ROOT

ROLES = {"reader": "omnievidence_reader", "app": "omnievidence_app"}
CONSOLE_USER = "omnievidence_console"  # login role with no privileges of its own (0005): RESET ROLE cannot escalate
MAX_ROWS = 500
PAGE = Path(__file__).with_name("console.html")
SITE_DIST = ROOT / "site" / "dist"  # static output of `npm --prefix site run build`; absent until built
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".json": "application/json", ".webp": "image/webp", ".png": "image/png", ".svg": "image/svg+xml",
         ".woff2": "font/woff2", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8"}
# Exact row counts in one statement: query_to_xml runs a count(*) per table.
STATS = """SELECT table_name AS name,
  (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I', table_name), false, true, '')))[1]::text::bigint AS rows
FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY table_name"""
AUDIT = """SELECT audit_event_id, event_time, actor, action, entity_table, entity_id
FROM audit_events ORDER BY audit_event_id DESC LIMIT 12"""


def jsonable(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat(timespec="seconds") if isinstance(v, datetime) else v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (bytes, memoryview)):
        return f"<{len(v)} bytes>"
    return v


def run(sql: str, role: str, url: str = DATABASE_URL) -> dict:
    if role not in ROLES:  # trust boundary: the role name is interpolated below
        return {"error": f"unknown role {role!r}"}
    t0 = time.perf_counter()
    try:
        with psycopg.connect(url, user=CONSOLE_USER) as c:
            c.execute(f"SET ROLE {ROLES[role]}")
            c.execute("SET LOCAL statement_timeout = '5s'")
            if role == "reader":
                c.execute("SET TRANSACTION READ ONLY")
            cur = c.execute(sql)
            cols = [d.name for d in cur.description] if cur.description else []
            rows = [[jsonable(v) for v in r] for r in cur.fetchmany(MAX_ROWS)] if cols else []
            out = {"columns": cols, "rows": rows, "rowcount": cur.rowcount, "status": cur.statusmessage,
                   "truncated": len(rows) == MAX_ROWS}
            c.commit()  # a reader transaction is READ ONLY, so committing it cannot write
    except psycopg.Error as e:
        return {"error": str(e).strip(), "sqlstate": e.sqlstate, "ms": (time.perf_counter() - t0) * 1000}
    return {**out, "ms": (time.perf_counter() - t0) * 1000}


def stats(url: str = DATABASE_URL) -> dict:
    with psycopg.connect(url, user=CONSOLE_USER) as c:
        c.execute("SET ROLE omnievidence_reader")
        tables = [{"name": n, "rows": r} for n, r in c.execute(STATS).fetchall()]
        cur = c.execute(AUDIT)
        cols = [d.name for d in cur.description]
        audit = [dict(zip(cols, map(jsonable, r))) for r in cur.fetchall()]
    return {"tables": tables, "audit": audit}


def named_queries() -> list[dict]:
    """The parameter-free named queries from db/queries, as one-click examples."""
    return [{"name": p.stem, "sql": s} for p in sorted((ROOT / "db" / "queries").glob("*.sql"))
            if "%(" not in (s := p.read_text(encoding="utf-8"))]


def site_file(url_path: str) -> Path | None:
    """The built-site file for a URL path, or None. Stays inside SITE_DIST: '..' and absolute paths resolve elsewhere."""
    root = SITE_DIST.resolve()
    target = (root / url_path.lstrip("/")).resolve()
    if not target.is_relative_to(root):
        return None
    if target.is_dir():
        target = target / "index.html"
    return target if target.is_file() else None


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        try:
            if path == "/console":
                self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif path == "/api/stats":
                self.send(200, stats())
            elif path == "/api/queries":
                self.send(200, named_queries())
            elif (f := site_file(path)) is not None:
                self.send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            else:
                self.send(404, {"error": "not found; build the website with: npm --prefix site run build"})
        except psycopg.Error as e:
            self.send(503, {"error": f"database unavailable: {e}"})

    def do_POST(self):
        if self.path != "/api/query":
            return self.send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            self.send(200, run(str(body.get("sql", "")), str(body.get("role", "reader"))))
        except (ValueError, psycopg.OperationalError) as e:
            self.send(400, {"error": str(e)})

    def log_message(self, *args):  # keep the terminal quiet
        pass


def main(port: int = 8765) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"OmniEvidence on {url} (website) and {url}/console (Ctrl+C to stop)", flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
