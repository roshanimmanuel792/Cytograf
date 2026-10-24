"""Test harness: each session builds a throwaway database from migrations, then loads the real-metadata and
SYNTHETIC provenance fixtures. Needs the project-local cluster (db/cluster.sh start) or TEST_ADMIN_URL."""
import psycopg
import pytest

from omnievidence.db import ROOT, fresh_database, migrate, query  # noqa: F401  (re-exported for test modules)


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
