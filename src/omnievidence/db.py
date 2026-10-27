"""Shared database helpers: connection URLs, named queries, throwaway databases, migrations."""
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
DATABASE_URL = make_url(os.environ.get("DATABASE_URL", "postgresql://postgres@localhost:55433/omnievidence")).set(
    drivername="postgresql").render_as_string(hide_password=False)
ADMIN_URL = make_url(os.environ.get("TEST_ADMIN_URL", "postgresql://postgres@localhost:55433/postgres"))
PG_BIN = Path(os.environ.get("PG_BIN", "C:/Program Files/PostgreSQL/18/bin"))


def query(name: str) -> str:
    return (ROOT / "db" / "queries" / f"{name}.sql").read_text()


def plain(v):
    """JSON-friendly value: Decimal -> float, date/time -> ISO text, interval -> seconds."""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if hasattr(v, "total_seconds"):
        return v.total_seconds()
    return v


def rows(con, name=None, sql=None, **params):
    """Run a named query (or `sql`) and return a list of {column: plain value} dicts."""
    cur = con.execute(sql or query(name), params or None)
    cols = [d.name for d in cur.description]
    return [{c: plain(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def fresh_database(name: str) -> str:
    """Drop and recreate `name`; return its libpq URL."""
    with psycopg.connect(ADMIN_URL.render_as_string(hide_password=False), autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return ADMIN_URL.set(database=name).render_as_string(hide_password=False)


def migrate(url: str, action: str = "upgrade", revision: str = "head") -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", make_url(url).set(drivername="postgresql+psycopg").render_as_string(hide_password=False))
    getattr(command, action)(cfg, revision)
