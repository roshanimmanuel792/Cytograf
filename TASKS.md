# Task Board

Mark `[x]` only after implementation and verification; use `[~]` for active work.

## M0 — evidence and setup
- [x] Inspect repository and Git status. (2026-10-21: planning docs only; not a Git repo)
- [x] Record Python, PostgreSQL, Docker, and package availability. (see CLAUDE.md "Current state")
- [x] Verify `.gitignore` and `.env.example`. (2026-10-21: `git init` approved; both added, excluding data/raw, data/processed, .pgdata, .env, .venv)
- [x] Audit candidate dataset source, terms, assay, subject/sample counts, coordinates, labels, and granularity. (2026-10-27: every scriptable source checked, incl. bioRxiv preprint and authors' code. Response criterion only in a supplement behind PMC's browser check (one manual step left); slide assignment and 3 undeposited samples final-unknown; CosMx/Dryad second-dataset candidate audited: no labels, not ingested)
- [x] Write `docs/dataset-audit.md` and ML eligibility decision. (decision: exploratory only)
- [x] Write `docs/requirements-and-query-workloads.md`. (W1–W15; approved 2026-10-21)

## M1 — DBMS design
- [x] Mermaid ER diagram. (`docs/er-diagram.md`; approved 2026-10-21)
- [x] Data dictionary with types, keys, nullability, constraints, descriptions. (approved 2026-10-21)
- [x] Candidate keys and functional dependencies. (in data dictionary; approved)
- [x] 1NF/2NF/3NF or BCNF rationale where appropriate. (in data dictionary; approved)
- [x] Intentional denormalization and reconciliation policy. (composite-FK `dataset_version_id`; design review D2; approved)
- [x] Lifecycle, state machine, and FK delete/update rules. (design review D4, §4; approved; import_jobs part implemented in 0001)
- [x] Map 8+ representative SQL queries to tables/indexes. (`docs/sql-catalogue.md`; approved)
- [x] Record major decisions as ADRs. (`docs/decisions/`: index of D1–D12 from the design review, plus D13 least privilege, D14 backup, D15 B5 outcome; 2026-10-27)

## M2 — schema and migrations
- [x] Configure PostgreSQL and migrations. (project-local cluster `db/cluster.sh`, port 55433; Alembic with hand-written SQL)
- [x] Implement initial schema, PK/FK/unique/check constraints. (0001 registry/metadata, 0002 provenance/experiments/benchmarks: all 27 tables; 0003 benchmarked indexes) (0001: 11 registry/scientific tables + audit + triggers + app role; provenance/experiment/benchmark tables are Slice B)
- [x] Add deterministic fixtures. (`data/fixtures/gse301720_metadata.sql`, real metadata only)
- [x] Test migration from empty DB. (upgrade → downgrade → upgrade, `tests/db/test_migrations.py`)
- [x] Test invalid FK/state, duplicate version, nullability, and migration regression. (16 rejection cases + app-role denials, `tests/db/test_constraints.py`)
- [x] Document one-command DB test setup. (README "Development setup": `uv run pytest`)

## M3 — ingestion and transactions
- [x] Source/dataset/version registration. (`omnievidence.ingest`; real GSE301720 registered 2026-10-24 as version 1)
- [x] File manifest and checksums. (74 files, 855 MB; 25/25 audit-appendix SHA-256 values match; Q1b recomputes the manifest in SQL)
- [x] Import-job state transitions. (T1 pending → T2 claim → T3 atomic → T4 failed; trigger-enforced)
- [x] Idempotency and duplicate policy. (re-run returns the existing version; failed attempts kept, retry allowed; `tests/integration/test_ingest.py`)
- [x] Duplicate-registration test.
- [x] Concurrent job-claim test: N workers race for one pending import job; exactly one wins and is audited once (`tests/db/test_concurrency.py`, T2, own database; mutant without the status guard fails 2/2; 2026-10-28) (Q1 at SQL level; the registration service itself is still open)
- [x] Injected failure/rollback test. (SQL level)
- [x] Concurrent duplicate-registration test. (2 and 8 sessions, `tests/db/test_concurrency.py`)
- [x] Audit events. (SECURITY DEFINER trigger on all 3 run/job tables; Q11/Q12 tested; 0006/D16: statement-level audit of every insert into 19 registry/provenance tables, with the effective role)
- [x] Ensure long-running analysis does not hold a DB transaction open. (hashing/parsing/ML run before any transaction; each registration is one short transaction)

## M4 — provenance and experiments
- [x] Pipeline versions, processing runs, and artifact references. (spatialrx registers h5ad + predictions artifacts with SHA-256)
- [x] Feature-set definitions and versions. (expression v1/v2, expression_spatial v1, definitions in JSONB)
- [x] Experiment definitions and input links. (experiments 1–2; one feature set per run, design review D8)
- [x] Split strategy and subject-level split membership. (LOSO, 8×8 assignments per experiment; Q13)
- [x] Model configuration and config hash. (ridge, logistic_regression)
- [x] Evaluation runs and typed metrics. (per-fold + aggregate with CI and n_subjects)
- [x] End-to-end lineage query. (Q3, dashboard Provenance page)
- [x] Missing/inconsistent lineage test. (composite-FK and RESTRICT tests in test_provenance.py; Q3 unknown-metric test)
- [x] Experiment reproducibility manifest. (Q18: natural-key JSON + sha256 per evaluation run; identical after dump/restore; 2026-10-27)

## M5 — advanced SQL
- [x] Multi-table lineage query. (Q3, Q4)
- [x] CTE cohort/quality summary. (Q5 GROUPING SETS, Q6)
- [x] Window-function ranking within comparable tasks. (Q7, Q11)
- [x] Failed/stale import and orphaned-artifact query. (Q8)
- [x] Version/checksum comparison. (Q9, Q1b)
- [x] Operational time-series aggregation. (Q10)
- [x] Optional materialized view + refresh/correctness test if justified. (not justified: no latency target failed)
- [x] Expected-result tests for 5+ queries. (13 queries tested)
- [x] Query purpose and interpretation documentation. (`docs/sql-catalogue.md`)

## M6 — DBMS benchmark lab
- [x] Repeatable synthetic generator and scale profiles. (`benchmarks/scenarios/generate.sql`, seed 42, profiles S/M)
- [x] Baseline `EXPLAIN (ANALYZE, BUFFERS)` output. (one JSON plan per variant in `benchmark_plans`)
- [x] Lineage join benchmark across scales. (B1/B2 at S, M and L; L 2026-10-27: B1 gap 3.8× → 6.4×)
- [x] Lookup before/after justified index. (B3, B4)
- [x] Transaction/concurrency benchmark. (B5, 2026-10-27: 2/4/8/16 sessions × 1,000 colliding rounds; `benchmarks/reports/2026-10-27-b5-concurrency.md`)
- [x] Optional view/materialized-view comparison if justified. (not justified; B7 skipped)
- [x] Persist environment, scale, repetitions, timings, rows, and plan references. (benchmark_* tables: 660 timed measurements in 13 runs, incl. B1–B3 of a first S run that aborted at B4 and was rerun)
- [x] Export raw results. (`benchmarks/results/*.json`)
- [x] Report median/spread and cache/warm-up protocol. (`benchmarks/reports/2026-10-24-index-benchmarks.md`; PG-cold/OS-warm at M and profile L in `2026-10-27-L-and-cold.md`; contaminated first attempt kept as void runs)
- [x] Measure index storage/write trade-offs where relevant. (sizes and build times exact; write overhead not resolvable at 5 reps, reported as such)
- [x] Document neutral/negative results. (B2 control neutral at M and slower at S; BRIN rejected)

## M7 — SpatialRx
- [x] Validate chosen dataset and metadata. (25/25 audited checksums match; spot counts derived from positions equal the audit)
- [x] Keep matrices in H5AD/Zarr, not row-per-value SQL. (data/processed/gse301720_lognorm.h5ad)
- [~] Basic QC and exploratory summaries. (cohort summaries Q5/Q6; per-spot QC metrics not computed)
- [x] Spatial neighborhoods/graphs if supported. (6 hex neighbours within a section; leakage test)
- [x] Register derived artifact lineage.
- [x] Expression-only baseline if supervised task is eligible. (task A, spot-level target)
- [x] Expression + spatial model if eligible. (task A)
- [x] Subject-level split and leakage-safe preprocessing. (gene selection, PCA, scaling fit on training patients only)
- [x] Report class balance, metrics, uncertainty, limitations. (design review §9 results; dashboard caveats)
- [x] Otherwise document exploratory-only pivot. (task C kept as a labelled negative control)

## M8 — API and dashboard
- [x] Dataset/version endpoints. (`/overview`, `/schema`, `/dataset-versions/{id}/manifest-check`, `/dataset-versions/{a}/diff/{b}`; D17)
- [x] Import status endpoint. (`/datasets/{accession}/imports`, `/health-check`)
- [x] Experiment/lineage endpoints. (`/metrics/{id}/lineage`, `/dataset-versions/{id}/impact`, `/evaluation-runs/{id}/manifest`, `/audit/{table}/{id}`)
- [x] Metrics/comparison endpoint. (`/experiments/{id}/metrics`, `/rankings/{metric}`, `/dataset-versions/{id}/cohort`, `/splits/{id}/coverage`)
- [x] Benchmark results endpoint. (`/benchmarks`; all 16 endpoints read-only as `omnievidence_api`, 11 tests, verified over HTTP on real data)
- [x] Dataset registry dashboard. (site `/` and `/registry`, Astro; replaced Streamlit 2026-10-25)
- [x] Provenance explorer. (site `/lineage`)
- [x] Experiment comparison view. (site `/science`: slope chart, spatial maps)
- [x] Benchmark/query-plan view. (site `/benchmarks`: IQR charts, plan diffs)
- [x] One app, one address: the built website at `/`, the console restyled to the site theme at `/console` (2026-10-28; `console.py`; path-traversal test).
- [x] Live SQL console and table/audit visualizer. (`omnievidence.console`, launched by `OmniEvidence.exe`; reader/app roles only via `omnievidence_console`; 5 tests; 2026-10-27)
- [~] Error, empty, and loading states. (static site built from exported data; spot maps load lazily; no empty-state for an unexported registry yet)

## M9 — release
- [x] Backup/restore procedure and test on disposable DB. (`omnievidence.backup`, D14; live registry verified: 28/28 table fingerprints match; `tests/db/test_backup.py`; `db/restore_drill.sh` onto a brand-new cluster passes after the roles-file fix)
- [x] Review least privilege and secrets. (migration 0004, D13: reader role, column-level lifecycle UPDATE, writers run as app role; found and fixed a latent pipeline-version overwrite; 0005: console login role after a proven `RESET ROLE` escape. No secrets in the repo: trust auth on localhost only)
- [x] Lint/tests/CI where practical. (`.github/workflows/ci.yml`: fresh PostgreSQL 18, migrations, full suite; green on GitHub 2026-10-27, 80 passed)
- [x] Clean setup verified from README. (2026-10-28: fresh clone of GitHub `40e6591`, `uv sync`, `db/cluster.sh init`, `alembic upgrade head`, `pytest`: 92 passed; API `/health` ok)
- [x] Finalize ER/data dictionary/SQL catalogue/benchmark protocol. (2026-10-27; roles, audit, Q18, API coverage, L/cold and baseline guard documented)
- [x] Write technical report using measured results only. (`docs/technical-report.md`)
- [x] Update README with exact commands and limitations. (status and limitations section; API, console, drill, L/cold commands)

**Next action:** FastAPI read endpoints over the named queries as `omnievidence_reader` (M8); PG-cold and L-profile benchmarks; CI.
