# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Read first
Read `README.md`, `PRD.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`, and `TASKS.md`. Then inspect the actual repository, Git status, conventions, and environment. Do not assume the repo is empty.

## Current state (update as milestones land)
- Git repo (branch `main`), uv project (`pyproject.toml`, `uv.lock`). Dev DB: project-local cluster `db/cluster.sh init|start|stop` in Git-ignored `.pgdata/`, localhost:55433, trust auth (not the Windows service).
- Commands: `uv run alembic upgrade head`; all DB tests `uv run pytest` (cluster must be running; builds throwaway `omnievidence_test` from migrations + `data/fixtures/gse301720_metadata.sql`); one test `uv run pytest tests/db/test_queries.py::test_q06_patient_level_comparison`.
- Migrations are hand-written SQL in `db/migrations/versions/`, run through the raw psycopg connection (multi-statement; `%` in PL/pgSQL is safe). Query files in `db/queries/` use psycopg `%(name)s` parameters.
- Status 2026-10-27: migrations 0001–0007 (all 27 tables + benchmarked indexes + least-privilege roles and console login role, D13 + insert audit, D16 + API login role, D17); 94 tests, run by GitHub Actions (`.github/workflows/ci.yml`, PostgreSQL 18 service, C locale) on every push (`tests/{db,integration,scientific}`). Real GSE301720 registered in the dev DB by `omnievidence.ingest`. B1–B4 measured at profiles S/M, B5 concurrency at 2–16 sessions (`benchmarks/reports/`). Backup/restore: `omnievidence.backup` (D14). Q18 reproducibility manifest. ADRs in `docs/decisions/` (D1–D12 live in `docs/design-review.md`). SpatialRx tasks A (spot-level, expression vs + spatial) and C (responder negative control) run by `omnievidence.spatialrx`. Website: `site/` (Astro 7 + TypeScript + GSAP, static). It never queries PostgreSQL: `uv run python -m omnievidence.export_site` writes `site/src/data/*.json` (named queries, run as the reader role) and the tissue WebP/spot JSON (Git-ignored), then `cd site && npm run dev|build`. The Streamlit dashboard was removed 2026-10-25. Next: technical report; second dataset only if per-patient labels become available (see `docs/dataset-audit.md`).
- Package `src/omnievidence` (hatchling, editable via `uv sync`): `db.py` shared helpers (also used by tests/benchmarks), `ingest.py`, `spatialrx.py`, `export_site.py`, `backup.py` (dump writes a roles file too; `db/restore_drill.sh` restores onto a fresh cluster), `api.py` (read-only FastAPI as `omnievidence_api`), `console.py` (one local app on 127.0.0.1:8765: the built website at `/` from `site/dist`, the live SQL console at `/console`, JSON under `/api`; launched by `OmniEvidence.exe`/`.cmd`, which builds the site once if `site/dist` is missing; logs in as `omnievidence_console`, never as a superuser, because typed SQL can undo `SET ROLE`). Writers (`ingest`, `spatialrx`) `SET ROLE omnievidence_app` (no DELETE, lifecycle-only UPDATE: use `ON CONFLICT DO NOTHING` + SELECT, never `DO UPDATE`); read paths `SET ROLE omnievidence_reader`. Site motion lives in `site/src/motion/` (one module per concern, torn down on `astro:before-swap`); tokens in `site/src/styles/tokens.css`; editorial copy in `site/src/content/site.ts`.
- Windows gotchas: `psql.exe` output is CRLF (strip `\r` before comparing); `pg_ctl start` must redirect stdout or the pipe stays open; Python `read_text()` defaults to cp1252, so pass `encoding="utf-8"`.
- Environment (checked 2026-10-21): Windows 11, 16 cores, 15 GB RAM; PowerShell 5.1 and Git Bash. PostgreSQL 18.4 runs as service `postgresql-x64-18` on localhost:5432, with binaries in `C:\Program Files\PostgreSQL\18\bin` (not on PATH; no DB credentials set up yet). No Docker. Python 3.12.10 and uv 0.12.1 are installed. Installed: sqlalchemy, psycopg2, fastapi, streamlit, pytest, pandas, scikit-learn. In the project venv: psycopg 3, Alembic, pytest. ML group (`uv sync` default): anndata, scanpy, squidpy, scikit-learn; plus streamlit and plotly. Heavy processing may run in Colab.

## Where things go
Follow the target layout in `README.md`, creating folders only when a milestone needs them: migrations → `db/migrations/`; named SQL → `db/queries/`; ADRs → `docs/decisions/`; tests → `tests/{unit,integration,db,scientific}/`; benchmark scenarios/raw results/reports → `benchmarks/`. Keep these in sync: `docs/er-diagram.md` and `docs/data-dictionary.md` with migrations; `docs/sql-catalogue.md` with `db/queries/` and their expected-result tests; each benchmark with `docs/benchmark-protocol.md`.

## Project priority
This is **DBMS-first**. OmniEvidence's relational design, integrity, provenance, advanced SQL, transactions, and measured performance are the primary contribution. SpatialRx provides the scientific workload and optional ML evaluation. Planning target: 50% DBMS, 30% science/ML, 20% API/UI/integration.

## Work style
- Use plan mode for a new milestone or multi-module change.
- Work in small, testable slices. Run relevant tests before expanding scope.
- Prefer a minimal, justified design over speculative complexity.
- Create only the folders/tables needed for the approved milestone.
- Follow existing repository conventions unless they conflict with requirements.
- Update `TASKS.md` only after a task is implemented and verified.
- Keep README commands accurate. Record significant choices as ADRs.

## Database rules
- PostgreSQL is authoritative for relational metadata, state, provenance, experiments, metrics, and benchmark records.
- Store large expression arrays in H5AD/Zarr or appropriate artifact storage, not one SQL row per matrix value.
- Use versioned migrations; do not make untracked schema changes.
- Enforce invariants with PK/FK/unique/check constraints and suitable nullability.
- Document functional dependencies and normalization; avoid update anomalies and needless over-normalization.
- Use parameterized SQL. Keep long-running scientific processing outside database transactions.
- Test idempotency, rollback, duplicate conflicts, retries, and concurrency.
- Avoid generic polymorphic references for critical relations if they prevent FK enforcement.
- Add indexes only for named workloads; measure with `EXPLAIN (ANALYZE, BUFFERS)` and document write/storage trade-offs.
- Do not add PostGIS, queues, distributed systems, or infrastructure without a concrete use case.

## Scientific integrity
- A dataset accession in planning notes is a candidate until source metadata is verified.
- Verify terms, assay, subject/sample counts, coordinates, label existence/granularity, and provenance before selecting a supervised task.
- Never invent dataset facts, scientific conclusions, metrics, timings, or speedups.
- If labels/sample size are unsuitable, do exploratory spatial analysis and explicitly state why predictive claims are unsupported.
- Keep all regions/cells from a subject in one split. Fit preprocessing and feature selection only on training folds.
- Compare expression-only vs expression + spatial only if the design supports it. The spatial model need not win.
- Report class counts, metrics, uncertainty when feasible, and limitations.

## Benchmarks
Every benchmark needs a question, baseline, variant, scale, environment, repetitions, warm-up/cache protocol, correctness check, raw results, and query plan. Use synthetic metadata for controlled DBMS scale tests and label it synthetic. Report median/spread, not just the best timing. Record negative results honestly.

## Tests and safety
- Run relevant tests after each change and broader tests at milestone boundaries.
- Do not delete user data, reset databases, rewrite Git history, or run destructive commands without explicit approval.
- Never commit credentials, secrets, restricted data, or large generated artifacts.
- If blocked by missing tools/network, explain the blocker and offer a verified alternative.
- Do not claim a command or test passed unless it actually ran successfully.

## End-of-slice report
Report: changes; files; commands/tests actually run and results; decisions/trade-offs; limitations/blockers; next smallest task.

## First action
Complete Phase 0: inspect repository and environment, verify the candidate dataset, and write the dataset audit. Then propose the schema/query workload design before implementing the first migration. Do not build the entire application immediately.
