"""M8: read-only HTTP API. Expected values come from the real-metadata and SYNTHETIC provenance fixtures."""
import re

import psycopg
import pytest
from fastapi.testclient import TestClient

from omnievidence.api import API_USER, create_app
from omnievidence.db import query


@pytest.fixture(scope="module")
def client(db_url):
    return TestClient(create_app(db_url))


def test_health_reports_read_only_api_login(client):
    assert client.get("/health").json() == {"status": "ok", "schema_revision": "0007", "db_user": API_USER, "read_only": True}


def test_lineage_and_manifest_match_sql(client, db_url):
    lin = client.get("/metrics/1/lineage").json()
    assert (lin["metric_name"], lin["value"], lin["accession"]) == ("roc_auc", 0.5, "GSE301720")
    with psycopg.connect(db_url) as c:
        sha = c.execute(query("q18_reproducibility_manifest"), {"evaluation_run_id": 1}).fetchone()[2]
    body = client.get("/evaluation-runs/1/manifest").json()
    assert body["manifest_sha256"] == sha and body["manifest"]["dataset"]["accession"] == "GSE301720"


def test_science_endpoints(client):
    assert [(g["label_value"], g["n_subjects"]) for g in client.get("/dataset-versions/1/cohort").json()] == [
        ("Non-Responder", 4), ("Responder", 4)]
    assert client.get("/splits/1/coverage").json()["n_folds"] == 8
    assert client.get("/dataset-versions/1/manifest-check").json()["manifest_matches"] is True


@pytest.mark.parametrize("path,status", [
    ("/metrics/999999/lineage", 404),        # valid id, no such metric
    ("/evaluation-runs/999999/manifest", 404),
    ("/metrics/0/lineage", 422),             # ids start at 1
    ("/metrics/abc/lineage", 422),
    ("/audit/import_jobs;DROP/1", 422),      # table name pattern
    ("/health-check?stale_after_hours=-1", 422),
])
def test_boundary_validation(client, path, status):
    assert client.get(path).status_code == status


def test_every_endpoint_answers_without_server_error(client):
    sample = {"accession": "GSE301720", "metric_name": "roc_auc", "entity_table": "import_jobs"}
    paths = [p for p, ops in client.get("/openapi.json").json()["paths"].items() if "get" in ops]
    assert len(paths) == 16
    for p in paths:
        r = client.get(re.sub(r"\{(\w+)\}", lambda m: sample.get(m.group(1), "1"), p))
        assert r.status_code in (200, 404), (p, r.status_code, r.text)


def test_api_login_cannot_write_even_without_read_only(db_url):
    with psycopg.connect(db_url, user=API_USER, autocommit=True) as c:
        c.execute("SET default_transaction_read_only = off")  # a session can lift its own read-only default...
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("INSERT INTO data_sources (name, base_url) VALUES ('api', 'https://example.org')")  # ...not its grants
