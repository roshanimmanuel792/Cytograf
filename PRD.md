# Product Requirements Document (PRD)

## 1. Product
**SpatialRx + OmniEvidence** — a database-centric platform for research data management, provenance, DBMS performance evaluation, and spatial-transcriptomics analysis.

**Primary contribution:** OmniEvidence, the relational system and its measured DBMS evaluation. **Secondary contribution:** SpatialRx, the scientific analysis and optional ML comparison.

## 2. Problem
Research metadata, processing settings, model outputs, and results often become scattered across notebooks and files. That makes results hard to reproduce, audit, compare, and query. ML evaluation can also be misleading when labels are weak or regions from the same subject leak across splits.

## 3. Goals
### P0 — required
- PostgreSQL schema with ER diagram, data dictionary, key constraints, and normalization rationale.
- Repeatable migrations, deterministic fixtures, and automated DB tests.
- Dataset/source registry, checksums, versions, import jobs, validation status.
- Pipeline, artifact, feature-set, and experiment provenance.
- Advanced SQL catalogue and tests.
- Benchmark lab with actual query plans, timings, and environment metadata.
- Transaction, idempotency, rollback, and concurrency tests.
- API/dashboard for registry, lineage, experiment results, and benchmarks.
- Explicit dataset/label eligibility gate before supervised ML.

### P1 — expected
- Audit trail, backup/restore test, least-privilege roles.
- Index and query-rewrite experiments.
- Subject-level evaluation comparing expression-only with expression + spatial features when valid.

### P2 — optional when justified
- PostGIS, materialized views, background workers, deployment automation.

## 4. Non-goals
- Clinical decision support or clinical validation.
- Guaranteeing spatial features outperform baseline.
- Storing every expression matrix value in SQL.
- Adding distributed systems or extra infrastructure just for complexity.
- Presenting synthetic DB benchmark data as biological evidence.

## 5. User stories
- Researcher: register dataset versions and trace every result to its exact inputs and configuration.
- Evaluator: inspect schema, normalization, SQL queries, constraints, query plans, and measured optimization trade-offs.
- Maintainer: recreate database from migrations, test failure paths, and restore a backup.

## 6. Functional requirements
**FR-01 Source registry:** source URL, accession, license/terms reference, description, metadata, and timestamps.

**FR-02 Versioning/integrity:** checksums, file manifests, import jobs, validation summary, and a documented duplicate/idempotency policy.

**FR-03 Scientific metadata:** represent subjects, samples, sections, and labels at the granularity supported by source data. Use pseudonymous keys; never invent treatment-response labels.

**FR-04 Provenance:** record pipeline version, parameters/config hash, environment, inputs, outputs, checksums, status, and code revision.

**FR-05 Feature sets:** version feature definitions and artifacts. Large arrays stay in H5AD/Zarr or suitable artifact storage.

**FR-06 Experiments:** record immutable input versions, split strategy and subject-level membership, model config, seed, code revision, metrics, uncertainty where supported, and artifacts.

**FR-07 Advanced SQL:** at least five tested queries: lineage joins; CTE-based cohort summaries; window-function ranking; failed/stale imports or orphan checks; version/checksum comparison; optionally operational time-series and materialized-view evaluation.

**FR-08 Optimization:** define baseline, hypothesis, variant, correctness check, data scale, environment, repetitions, `EXPLAIN (ANALYZE, BUFFERS)`, and real timings. Report negative results too.

**FR-09 Transactions:** atomic import registration, rollback after failure, concurrent duplicate protection, retries, and justified isolation level.

**FR-10 Security:** parameterized SQL, least privilege, environment-based secrets, audit events, no secrets or restricted data in Git.

**FR-11 SpatialRx/ML gate:** inspect labels and sample count first. If eligible, compare expression-only and expression + spatial features with subject-level splits and leakage-safe preprocessing. Otherwise provide exploratory analysis and document why prediction is unsupported.

**FR-12 API/UI:** typed endpoints and dashboard for datasets, import status, lineage, experiments, metrics, and DBMS benchmark results.

## 7. Candidate entities
Evaluate the need for `data_sources`, `datasets`, `dataset_versions`, `dataset_files`, `import_jobs`, `subjects`, `samples`, `tissue_sections`, `sample_labels`, `pipeline_versions`, `processing_runs`, `artifacts`, `feature_sets`, `experiments`, `experiment_inputs`, `split_definitions`, `split_memberships`, `model_configs`, `evaluation_runs`, `metrics`, `audit_events`, `benchmark_scenarios`, `benchmark_runs`, and `benchmark_measurements`.

This is a candidate list, not a mandate to create one table per noun. Justify tables with functional dependencies, lifecycle, integrity, and query patterns. Avoid both update anomalies and needless fragmentation.

## 8. Non-functional requirements
- Reproducible migrations and fixtures.
- Database-enforced integrity.
- Traceable experiment metrics.
- Measured, reproducible benchmarks.
- Resource-aware local development (target typical 16 GB RAM laptop; heavy processing may run in Colab).
- Public/licensed data, pseudonymous subject IDs, and no unnecessary personal information.

## 9. Acceptance criteria
- [ ] New developer can create database and apply migrations from scratch.
- [ ] ER diagram, data dictionary, keys, constraints, and normalization decisions are documented.
- [ ] FK/check/unique constraints are tested.
- [ ] Duplicate registration and import idempotency are tested.
- [ ] Injected import failure leaves no partial atomic state.
- [ ] Concurrent duplicate registration preserves uniqueness.
- [ ] At least five advanced SQL queries have expected-result tests.
- [ ] At least three benchmark scenarios preserve actual timings and query plans.
- [ ] Report documents data scale, environment, method, and limitations.
- [ ] Experiment metric can be traced to dataset version, processing run, feature set, split, model config, and code revision.
- [ ] Dataset audit supports the chosen scientific scope; ML splits avoid subject leakage.
- [ ] Secrets and large source data are excluded from Git.

## 10. Success measures
Engineering: fresh migration success, DB test pass rate, lineage completeness, advanced query count, reproducible benchmark count, backup restore outcome. Scientific: independent subject counts, label quality, held-out metrics and uncertainty if appropriate. Do not make outperforming the baseline a success requirement.
