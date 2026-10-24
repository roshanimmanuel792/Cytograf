"""DB test harness: each session builds a throwaway database from migrations, then loads the real-metadata and SYNTHETIC provenance fixtures.

Needs the project-local cluster (db/cluster.sh start) or TEST_ADMIN_URL pointing at a role that can create databases.
"""
import os
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
ADMIN_URL = make_url(os.environ.get("TEST_ADMIN_URL", "postgresql://postgres@localhost:55433/postgres"))


def query(name: str) -> str:
    return (ROOT / "db" / "queries" / f"{name}.sql").read_text()


def fresh_database(name: str) -> str:
    """Drop and recreate `name`; return its libpq URL."""
    with psycopg.connect(ADMIN_URL.render_as_string(hide_password=False), autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return ADMIN_URL.set(database=name).render_as_string(hide_password=False)


def migrate(url: str, action: str = "upgrade", revision: str = "head") -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", make_url(url).set(drivername="postgresql+psycopg").render_as_string(hide_password=False))
    getattr(command, action)(cfg, revision)


@pytest.fixture(scope="session")
def db_url() -> str:
    url = fresh_database("omnievidence_test")
    migrate(url)
    with psycopg.connect(url, autocommit=True) as c:
        for fixture in ("gse301720_metadata.sql", "synthetic_provenance.sql"):
            c.execute((ROOT / "data" / "fixtures" / fixture).read_text())
    return url


@pytest.fixture
def conn(db_url):
    """One transaction per test, always rolled back, so tests cannot see each other's writes."""
    with psycopg.connect(db_url) as c:
        yield c
        c.rollback()
