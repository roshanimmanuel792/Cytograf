# SpatialRx + OmniEvidence

**A DBMS-first research-data management and spatial-transcriptomics ML evaluation platform.**

OmniEvidence is the primary engineering contribution: relational data design, integrity, versioning, provenance, advanced SQL, transactions, query optimization, and measured database performance. SpatialRx supplies the biological workload and cautious ML evaluation.

## Core principles
- PostgreSQL is the source of truth for metadata, versions, jobs, lineage, experiments, metrics, and benchmark records.
- Store large expression matrices in H5AD/AnnData or Zarr, not as one SQL row per matrix value.
- Verify dataset labels and independent subject counts before supervised learning.
- Keep all regions/cells from one subject in the same evaluation split.
- Never invent scientific metrics, benchmark numbers, or speedups.
- Treat GSE301720 as a candidate only until its source metadata, labels, and license are verified.

## Stack
PostgreSQL; psycopg 3; Alembic (hand-written SQL); Python; FastAPI (read-only API); a static Astro + GSAP site (replaced Streamlit); Scanpy/AnnData; Squidpy where useful; scikit-learn; pytest; optional Docker Compose. Consider PostGIS only when a concrete database-side spatial query justifies it.

## DBMS contribution
1. ER model, data dictionary, functional dependencies, and normalization rationale.
2. PK/FK/unique/check constraints and migration tests.
3. Advanced SQL: multi-table joins, CTEs, window functions, cohort aggregation, lineage and audit queries.
4. Index experiments with `EXPLAIN (ANALYZE, BUFFERS)`.
5. Transaction rollback, idempotent ingestion, duplicate/concurrency tests, and state transitions.
6. Versioned provenance from dataset checksum to processing run, feature set, split, configuration, code revision, and metric.
7. Repeatable DBMS benchmarks with actual results and trade-offs.
8. Backup/restore and least-privilege documentation.

## Status and limitations
The full write-up, using measured results only, is in [`docs/technical-report.md`](docs/technical-report.md). Decisions are in [`docs/decisions/`](docs/decisions/README.md).
- **Database:** 7 migrations; every invariant is a constraint or trigger; 4 least-privilege roles; insert and status audit; tested backup and a restore drill onto a fresh cluster; B1–B5 benchmarks. CI runs the full test suite on PostgreSQL 18 on every push.
- **Science: exploratory only.** GSE301720 has 8 patients, and the paper does not state its responder criterion (only an inaccessible supplement does), so no predictive or clinical claim is made. See [`docs/dataset-audit.md`](docs/dataset-audit.md).
- **Not production-hardened:** trust authentication on localhost with password-less roles; a deployment needs passwords, TLS and network rules.

## Development setup (Windows, Git Bash)
Requires PostgreSQL 18 binaries (default `C:\Program Files\PostgreSQL\18\bin`; override with `PG_BIN`) and `uv`.
```bash
uv sync                      # Python 3.12 venv with psycopg 3, Alembic, pytest
db/cluster.sh init           # one-time: project-local cluster in .pgdata/ (localhost:55433, trust auth) + database omnievidence
db/cluster.sh start          # later sessions (stop with: db/cluster.sh stop)
uv run alembic upgrade head  # migrate the dev database
uv run pytest                # DB tests: build a throwaway omnievidence_test database from migrations + fixture
uv run pytest tests/db/test_queries.py::test_q05_cohort_summary_matches_audit   # one test

# real data, ML and the website
curl -fL -C - -o data/raw/GSE301720/GSE301720_RAW.tar https://ftp.ncbi.nlm.nih.gov/geo/series/GSE301nnn/GSE301720/suppl/GSE301720_RAW.tar
curl -fL -o data/raw/GSE301720/GSE301720_series_matrix.txt.gz https://ftp.ncbi.nlm.nih.gov/geo/series/GSE301nnn/GSE301720/matrix/GSE301720_series_matrix.txt.gz
uv run python -m omnievidence.ingest data/raw/GSE301720 GSE301720 v1-full   # extract, checksum, register (idempotent)
uv run python -m omnievidence.spatialrx                                      # LOPO evaluations + lineage
uv run python benchmarks/run.py S M L                                        # SYNTHETIC index benchmarks, warm (L: ~1 h, ~6 GB)
uv run python benchmarks/run.py --cold M                                     # same at M, PG-cold/OS-warm (restarts the cluster)
uv run python benchmarks/b5_concurrency.py                                   # SYNTHETIC concurrency benchmark B5 (~1 min)
uv run python -m omnievidence.backup dump backups/omnievidence.dump          # logical backup (pg_dump -Fc; backups/ is Git-ignored)
uv run python -m omnievidence.backup restore backups/omnievidence.dump omnievidence_restore   # into a NEW db, then fingerprint-verify
db/restore_drill.sh                                                         # disaster-recovery drill on a brand-new throwaway cluster
uv run uvicorn omnievidence.api:app                                         # read-only REST API, http://127.0.0.1:8000/docs
uv run python -m omnievidence.export_site                                   # registry -> site/src/data/*.json + tissue WebP
uv run python -m omnievidence.console                                       # live SQL console + table/audit visualizer, http://127.0.0.1:8765
cd site && npm install && npm run dev                                       # http://localhost:4321 (npm run build -> site/dist)
```
On Windows, double-click `OmniEvidence.exe` (or `OmniEvidence.cmd`): it starts the cluster, migrates to head and opens the console. Build the .exe with `toolsuild-exe.cmd`; it is Git-ignored. The console logs in as `omnievidence_console`, so typed SQL can act only as the read-only reader or the no-DELETE app role (D13).

The cluster is independent of any PostgreSQL Windows service. Connection settings are in `.env.example` (`DATABASE_URL`, `TEST_ADMIN_URL`); export them to target a different server.

## Target structure
```text
.
├── CLAUDE.md
├── README.md
├── PRD.md
├── ARCHITECTURE.md
├── IMPLEMENTATION_PLAN.md
├── TASKS.md
├── docs/
│   ├── dataset-audit.md
│   ├── er-diagram.md
│   ├── data-dictionary.md
│   ├── sql-catalogue.md
│   ├── benchmark-protocol.md
│   └── decisions/
├── db/migrations/
├── db/queries/
├── src/omnievidence/            # db helpers, ingest, spatialrx, export_site, backup, console, api
├── site/                        # Astro + GSAP website (content in site/src/data, generated)
├── tests/{unit,integration,db,scientific}/
├── benchmarks/{scenarios,results,reports}/
├── data/{raw,processed,fixtures}/
└── .env.example
```
Create folders only when a milestone needs them. Raw and processed data, secrets, and large artifacts must be excluded from Git.

## First steps
1. Read `CLAUDE.md`, `PRD.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_PLAN.md`, and `TASKS.md`.
2. Inspect repository and environment before editing.
3. Complete dataset audit before supervised ML.
4. Design schema and representative query workloads before writing migrations.
5. Use small increments, tests, and short architecture decision records (ADRs).

## First-version acceptance
- Fresh database can be built from migrations.
- Constraints and integration tests demonstrate integrity.
- At least five advanced SQL queries are tested against deterministic fixtures.
- At least three DBMS benchmark scenarios store actual timings and query plans.
- An experiment metric is traceable through its lineage.
- The scientific report is cautious about labels, sample size, leakage, and generalization.
