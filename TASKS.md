# Task Board

Mark `[x]` only after implementation and verification; use `[~]` for active work.

## M0 — evidence and setup
- [x] Inspect repository and Git status. (2026-10-21: planning docs only; not a Git repo)
- [x] Record Python, PostgreSQL, Docker, and package availability. (see CLAUDE.md "Current state")
- [x] Verify `.gitignore` and `.env.example`. (2026-10-21: `git init` approved; both added, excluding data/raw, data/processed, .pgdata, .env, .venv)
- [~] Audit candidate dataset source, terms, assay, subject/sample counts, coordinates, labels, and granularity. (NCBI terms verified; open: response criterion, slide assignment, 3 excluded samples, GEO disclaimer text)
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
- [ ] Record major decisions as ADRs. (decisions D1–D12 listed in `docs/design-review.md`; ADRs written after approval)

## M2 — schema and migrations
- [x] Configure PostgreSQL and migrations. (project-local cluster `db/cluster.sh`, port 55433; Alembic with hand-written SQL)
- [~] Implement initial schema, PK/FK/unique/check constraints. (0001: 11 registry/scientific tables + audit + triggers + app role; provenance/experiment/benchmark tables are Slice B)
- [x] Add deterministic fixtures. (`data/fixtures/gse301720_metadata.sql`, real metadata only)
- [x] Test migration from empty DB. (upgrade → downgrade → upgrade, `tests/db/test_migrations.py`)
- [x] Test invalid FK/state, duplicate version, nullability, and migration regression. (16 rejection cases + app-role denials, `tests/db/test_constraints.py`)
- [x] Document one-command DB test setup. (README "Development setup": `uv run pytest`)

## M3 — ingestion and transactions
- [ ] Source/dataset/version registration.
- [ ] File manifest and checksums.
- [ ] Import-job state transitions.
- [ ] Idempotency and duplicate policy.
- [x] Duplicate-registration test. (Q1 at SQL level; the registration service itself is still open)
- [x] Injected failure/rollback test. (SQL level)
- [x] Concurrent duplicate-registration test. (2 and 8 sessions, `tests/db/test_concurrency.py`)
- [ ] Audit events.
- [ ] Ensure long-running analysis does not hold a DB transaction open.

## M4 — provenance and experiments
- [ ] Pipeline versions, processing runs, and artifact references.
- [ ] Feature-set definitions and versions.
- [ ] Experiment definitions and input links.
- [ ] Split strategy and subject-level split membership.
- [ ] Model configuration and config hash.
- [ ] Evaluation runs and typed metrics.
- [ ] End-to-end lineage query.
- [ ] Missing/inconsistent lineage test.
- [ ] Experiment reproducibility manifest.

## M5 — advanced SQL
- [ ] Multi-table lineage query.
- [ ] CTE cohort/quality summary.
- [ ] Window-function ranking within comparable tasks.
- [ ] Failed/stale import and orphaned-artifact query.
- [ ] Version/checksum comparison.
- [ ] Operational time-series aggregation.
- [ ] Optional materialized view + refresh/correctness test if justified.
- [ ] Expected-result tests for 5+ queries.
- [ ] Query purpose and interpretation documentation.

## M6 — DBMS benchmark lab
- [ ] Repeatable synthetic generator and scale profiles.
- [ ] Baseline `EXPLAIN (ANALYZE, BUFFERS)` output.
- [ ] Lineage join benchmark across scales.
- [ ] Lookup before/after justified index.
- [ ] Transaction/concurrency benchmark.
- [ ] Optional view/materialized-view comparison if justified.
- [ ] Persist environment, scale, repetitions, timings, rows, and plan references.
- [ ] Export raw results.
- [ ] Report median/spread and cache/warm-up protocol.
- [ ] Measure index storage/write trade-offs where relevant.
- [ ] Document neutral/negative results.

## M7 — SpatialRx
- [ ] Validate chosen dataset and metadata.
- [ ] Keep matrices in H5AD/Zarr, not row-per-value SQL.
- [ ] Basic QC and exploratory summaries.
- [ ] Spatial neighborhoods/graphs if supported.
- [ ] Register derived artifact lineage.
- [ ] Expression-only baseline if supervised task is eligible.
- [ ] Expression + spatial model if eligible.
- [ ] Subject-level split and leakage-safe preprocessing.
- [ ] Report class balance, metrics, uncertainty, limitations.
- [ ] Otherwise document exploratory-only pivot.

## M8 — API and dashboard
- [ ] Dataset/version endpoints.
- [ ] Import status endpoint.
- [ ] Experiment/lineage endpoints.
- [ ] Metrics/comparison endpoint.
- [ ] Benchmark results endpoint.
- [ ] Dataset registry dashboard.
- [ ] Provenance explorer.
- [ ] Experiment comparison view.
- [ ] Benchmark/query-plan view.
- [ ] Error, empty, and loading states.

## M9 — release
- [ ] Backup/restore procedure and test on disposable DB.
- [ ] Review least privilege and secrets.
- [ ] Lint/tests/CI where practical.
- [ ] Clean setup verified from README.
- [ ] Finalize ER/data dictionary/SQL catalogue/benchmark protocol.
- [ ] Write technical report using measured results only.
- [ ] Update README with exact commands and limitations.

**Next action:** M2 Slice B (provenance + experiment tables, migration 0002). ML scope proposal in `docs/design-review.md` §9 awaits a decision.
