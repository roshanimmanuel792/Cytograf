# Implementation Plan

## Rules
Build in small, tested slices. DBMS design and correctness come before ML. Inspect repository and environment before edits. Use migrations, deterministic fixtures, and ADRs. At each milestone report changed files, tests actually run, trade-offs, blockers, and update `TASKS.md` only for verified work.

## Phase 0 — repository and dataset evidence
1. Inspect repository, Git status, conventions, Python/PostgreSQL/Docker availability.
2. Check `.gitignore` and `.env.example`.
3. Verify candidate dataset source and terms; GSE301720 is only a candidate until checked.
4. Record assay, independent subjects, samples/sections, coordinates, labels and granularity, license, and checksums.
5. Create `docs/dataset-audit.md` and decide supervised-ML eligibility.

**Exit:** reproducible setup plan and evidence-backed dataset decision.

## Phase 1 — DBMS design (highest priority)
1. Create `docs/requirements-and-query-workloads.md` with 8–12 representative queries.
2. Draw Mermaid ER diagram in `docs/er-diagram.md`.
3. Create `docs/data-dictionary.md`.
4. Document candidate keys, functional dependencies, normalization, intentional denormalization, lifecycle, and delete/update rules.
5. Map indexes to query workloads and write short ADRs.

**Exit:** schema and queries can be explained before implementation.

## Phase 2 — schema and migrations
1. Configure PostgreSQL and migration tool.
2. Implement initial schema with PK/FK/unique/check constraints.
3. Add deterministic fixtures.
4. Test fresh migration, invalid FK/state, duplicate version, nullability, and migration regression.
5. Provide one documented command for DB tests.

**Exit:** empty DB -> migrations -> fixtures -> passing tests.

## Phase 3 — ingestion and transactions
1. Implement source/dataset/version registration and file manifest/checksums.
2. Implement import job state transitions and idempotency policy.
3. Validate metadata and file format before completion.
4. Test duplicate registration, injected failure/rollback, concurrent duplicate registration, and retries.
5. Add audit events. Keep long-running file work outside DB transactions.

**Exit:** repeatable ingestion without partial state after failed atomic operations.

## Phase 4 — provenance and experiments
1. Register pipeline versions, processing runs, artifacts, feature sets, experiments, inputs, split definitions, model configs, evaluation runs, and metrics.
2. Add code revision, environment, and config hashes.
3. Implement end-to-end lineage query and reproducibility manifest.
4. Test missing/inconsistent lineage handling.

**Exit:** a metric can be traced to immutable inputs and configuration.

## Phase 5 — advanced SQL
Implement/test at least five: lineage joins; CTE cohort/quality summary; window-function ranking with comparable-task filters; stale/failed import and orphan query; version/checksum comparison; operational time series. Add a materialized view only if a real workload justifies it.

**Exit:** deterministic expected-result tests and query documentation.

## Phase 6 — DBMS benchmark lab
1. Build a deterministic synthetic metadata generator and scale profiles.
2. Capture baseline plans using `EXPLAIN (ANALYZE, BUFFERS)`.
3. Benchmark at least three scenarios: lineage join at increasing scales; lookup before/after justified index; transaction/concurrency behavior. Optional view/materialized-view comparison if justified.
4. Record PostgreSQL version, hardware, scale, index definitions, cache protocol, repetitions, timings, buffers, rows, and plan references.
5. Check correctness before performance; persist raw data and export CSV/JSON.
6. Report median/spread and index storage/write trade-offs where measured. Record negative results.

**Exit:** reproducible benchmark commands and honest report with real measurements.

## Phase 7 — SpatialRx science and optional ML
1. Load and validate metadata; keep large matrices in H5AD/Zarr.
2. Run Scanpy QC/exploration and Squidpy spatial analysis when suitable.
3. Register artifacts and feature definitions in PostgreSQL.
4. If labels/sample size support it, compare expression-only baseline with expression + spatial features.
5. Use subject-level splits/group CV; prevent preprocessing/feature-selection leakage.
6. Report class balance, metrics, uncertainty, and limitations.
7. Otherwise document exploratory-only scope and why supervised claims are not justified.

**Exit:** reproducible scientific workflow whose claims match the evidence.

## Phase 8 — API and dashboard
Add typed FastAPI routes for datasets, versions, import jobs, lineage, experiments, metrics, and benchmarks. Build Streamlit views for registry, provenance, comparisons, and query plans. Test error/empty/loading states and parameter handling.

## Phase 9 — reliability and release
Document least privilege, secret handling, backup/restore; verify restore on disposable DB; test clean setup and migrations; add CI if practical; finalize ER/data dictionary/SQL catalogue/benchmark protocol and technical report.

## Effort allocation
- **50% DBMS design, implementation, correctness, and performance**
- **30% scientific pipeline and ML evaluation**
- **20% API/dashboard/integration**

These are planning targets. Rebalance if dataset evidence changes scope.
