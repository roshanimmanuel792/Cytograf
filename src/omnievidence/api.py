"""Read-only HTTP API over the named queries (M8).

Every endpoint runs one file from db/queries/ with typed, validated parameters. It logs in as omnievidence_api
(migration 0007: inherits the reader role, read-only by default), so it cannot write even if a query or this code is
wrong. It never accepts SQL. Lookups of one entity return 404 when the query finds nothing; collections return [].

Usage: uv run uvicorn omnievidence.api:app        # http://127.0.0.1:8000, interactive docs at /docs
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Path, Query

from omnievidence.db import DATABASE_URL, rows

API_USER = "omnievidence_api"
Id = Annotated[int, Path(ge=1)]  # Annotated, not a shared Path(): FastAPI would merge the parameters


def create_app(url: str = DATABASE_URL) -> FastAPI:
    app = FastAPI(title="OmniEvidence API", version="1.0.0",
                  description="Read-only access to the OmniEvidence registry: datasets, imports, lineage, experiments, "
                              "metrics, audit and benchmarks. Every response comes from a named SQL query.")

    def run(name: str, one: bool = False, **params):
        # shortcut: one connection per request, no pool; add psycopg_pool if request rates ever need it
        with psycopg.connect(url, user=API_USER) as c:
            out = rows(c, name, **params)
        if not one:
            return out
        if not out:
            raise HTTPException(404, f"{name}: no result for {params}")
        return out[0]

    @app.get("/health", tags=["system"])
    def health():
        with psycopg.connect(url, user=API_USER) as c:
            rev, user, ro = c.execute("SELECT (SELECT version_num FROM alembic_version), current_user, "
                                      "current_setting('transaction_read_only')").fetchone()
        return {"status": "ok", "schema_revision": rev, "db_user": user, "read_only": ro == "on"}

    @app.get("/overview", tags=["registry"], summary="Headline counts (Q14)")
    def overview():
        return run("q14_registry_overview", one=True)

    @app.get("/schema", tags=["registry"], summary="Tables with exact row and constraint counts (Q17)")
    def schema():
        return run("q17_schema_catalog")

    @app.get("/datasets/{accession}/imports", tags=["registry"], summary="Latest import attempt per idempotency key (Q2)")
    def imports(accession: str = Path(max_length=64)):
        return run("q02_import_status", accession=accession)

    @app.get("/dataset-versions/{dataset_version_id}/manifest-check", tags=["registry"],
             summary="Recompute the manifest checksum in SQL and compare (Q1b)")
    def manifest_check(dataset_version_id: Id):
        return run("q01b_verify_manifest", one=True, dataset_version_id=dataset_version_id)

    @app.get("/dataset-versions/{dataset_version_id}/impact", tags=["lineage"],
             summary="Everything derived from a dataset version (Q4)")
    def impact(dataset_version_id: Id):
        return run("q04_version_impact", dataset_version_id=dataset_version_id)

    @app.get("/dataset-versions/{dataset_version_id}/cohort", tags=["science"],
             summary="Patient-level cohort comparison by a label (Q6)")
    def cohort(dataset_version_id: Id, label_name: str = Query("response status", max_length=64)):
        return run("q06_cohort_compare", dataset_version_id=dataset_version_id, label_name=label_name)

    @app.get("/dataset-versions/{from_version}/diff/{to_version}", tags=["registry"],
             summary="Files added, removed or changed between two versions (Q9)")
    def diff(from_version: Id, to_version: Id):
        return run("q09_version_diff", from_version=from_version, to_version=to_version)

    @app.get("/metrics/{metric_id}/lineage", tags=["lineage"], summary="Forward lineage of one metric (Q3)")
    def lineage(metric_id: Id):
        return run("q03_metric_lineage", one=True, metric_id=metric_id)

    @app.get("/experiments/{experiment_id}/metrics", tags=["science"], summary="All metrics of an experiment (Q16)")
    def experiment_metrics(experiment_id: Id):
        return run("q16_experiment_metrics", experiment_id=experiment_id)

    @app.get("/rankings/{metric_name}", tags=["science"], summary="Runs ranked within comparable tasks (Q7)")
    def rankings(metric_name: str = Path(max_length=64)):
        return run("q07_rank_runs", metric_name=metric_name)

    @app.get("/splits/{split_id}/coverage", tags=["science"], summary="Split leakage and coverage check (Q13)")
    def coverage(split_id: Id):
        return run("q13_split_coverage", one=True, split_id=split_id)

    @app.get("/evaluation-runs/{evaluation_run_id}/manifest", tags=["lineage"],
             summary="Reproducibility manifest and its sha256 (Q18)")
    def manifest(evaluation_run_id: Id):
        return run("q18_reproducibility_manifest", one=True, evaluation_run_id=evaluation_run_id)

    @app.get("/audit/{entity_table}/{entity_id}", tags=["audit"], summary="Audit history of one job or run (Q11)")
    def audit(entity_table: Annotated[str, Path(pattern=r"^[a-z_]{1,63}$")], entity_id: Id):
        return run("q11_audit_history", entity_table=entity_table, entity_id=entity_id)

    @app.get("/health-check", tags=["system"], summary="Stale/failed imports and orphaned artifacts, as of now (Q8)")
    def health_check(stale_after_hours: float = Query(6, gt=0, le=24 * 365)):
        return run("q08_health_check", as_of=datetime.now(timezone.utc), stale_after=timedelta(hours=stale_after_hours))

    @app.get("/benchmarks", tags=["benchmarks"], summary="Latest run per scenario and profile (Q15)")
    def benchmarks():
        return run("q15_benchmark_summary")

    return app


app = create_app()
