# Architecture — SpatialRx + OmniEvidence

## 1. Principle
PostgreSQL is the authoritative registry for metadata, workflow state, provenance, experiment configurations, metrics, and benchmark results. Large expression matrices and scientific arrays remain in H5AD/AnnData, Zarr, or appropriate artifact storage. The database records stable references, checksums, versions, manifests, and summaries.

## 2. Logical flow
```text
Public data source
  -> ingestion + validation
  -> raw/processed H5AD or Zarr artifacts
  -> PostgreSQL registry (sources, versions, jobs, checksums)
  -> Scanpy/Squidpy processing and spatial feature generation
  -> experiment registry (inputs, split, config, code revision)
  -> scikit-learn evaluation when labels support it
  -> PostgreSQL metrics + lineage
  -> FastAPI -> Streamlit dashboard
  -> SQL catalogue + DBMS benchmark lab
```

## 3. Suggested stack
- PostgreSQL; SQLAlchemy 2.x or psycopg as the primary access layer.
- Alembic or another versioned migration tool.
- FastAPI + Pydantic; Streamlit.
- AnnData/H5AD, Scanpy, Squidpy where appropriate.
- scikit-learn; pytest.
- Optional Docker Compose.
- Optional PostGIS only if a real database-side spatial query is justified and benchmarked.

## 4. Candidate schema

### Source and import
- `data_sources(source_id PK, name, source_url, license_ref, created_at, metadata_json)`
- `datasets(dataset_id PK, source_id FK, accession, title, description, created_at)`
- `dataset_versions(dataset_version_id PK, dataset_id FK, version_label, content_checksum, created_at, status, validation_summary, UNIQUE(dataset_id, content_checksum))`
- `dataset_files(dataset_file_id PK, dataset_version_id FK, relative_path, format, checksum, byte_size, role, UNIQUE(dataset_version_id, relative_path))`
- `import_jobs(import_job_id PK, dataset_version_id FK nullable while pending, status, started_at, finished_at, idempotency_key UNIQUE, error_summary, validation_report_ref)`

### Scientific metadata
- `subjects(subject_id PK, dataset_version_id FK, pseudonymous_source_key, metadata_json, UNIQUE(dataset_version_id, pseudonymous_source_key))`
- `samples(sample_id PK, subject_id FK, sample_key, sample_metadata, UNIQUE(subject_id, sample_key))`
- `tissue_sections(section_id PK, sample_id FK, section_key, coordinate_system, metadata_json, UNIQUE(sample_id, section_key))`
- `sample_labels` or a more suitable typed label model records label, value, provenance, granularity, and quality where supplied.

Label granularity must match the source. Do not represent a patient-level label as independent evidence for each cell.

### Processing and artifacts
- `pipeline_versions(pipeline_version_id PK, pipeline_name, version/revision, config_schema, code_revision, environment_ref)`
- `processing_runs(processing_run_id PK, pipeline_version_id FK, config_hash, status, start/end timestamps, log_ref, error_summary)`
- `artifacts(artifact_id PK, processing_run_id FK nullable, artifact_type, URI/path, checksum, format, byte_size, created_at)`
- `feature_sets(feature_set_id PK, artifact_id FK, feature_family, definition_json, version, checksum, created_at)`
- Add spatial graph configuration records only if they need independent reuse/versioning.

### Experiments
- `experiments(experiment_id PK, name, task_definition, status, created_at)`
- `experiment_inputs` links an experiment to typed dataset-version or feature-set references.
- `split_definitions(split_id PK, experiment_id FK, strategy, seed, config, leakage_policy)`
- `split_memberships(split_id FK, subject_id FK, partition, PK(split_id, subject_id))`
- `model_configs(model_config_id PK, family, config_json, config_hash)`
- `evaluation_runs(evaluation_run_id PK, experiment_id FK, split_id FK, model_config_id FK, code_revision, environment_ref, status, start/end timestamps)`
- `metrics(metric_id PK, evaluation_run_id FK, metric_name, value, unit, partition, sample_count, metadata_json)`

### Audit and benchmark
- `audit_events(audit_event_id PK, event_time, actor/service, action, entity reference, correlation_id, details_json)`; application permissions should make this append-only.
- `benchmark_scenarios(benchmark_scenario_id PK, name, version, description, query_id, scale_profile)`
- `benchmark_runs(benchmark_run_id PK, scenario_id FK, db_version, environment_json, started_at, warmup_policy, repetitions, status)`
- `benchmark_measurements(measurement_id PK, benchmark_run_id FK, variant, repetition, elapsed_ms, rows_returned, shared_hit_blocks, shared_read_blocks, plan_ref, correctness_passed)`

Finalize this model after the data audit and query workload design. Avoid generic polymorphic foreign keys for critical links when they prevent referential integrity.

## 5. Normalization and integrity
Document candidate keys, functional dependencies, 1NF/2NF/3NF or BCNF rationale where relevant, intentional denormalizations and their refresh policy, nullability, state constraints, and FK delete/update rules. Use JSONB for validated versioned configuration or source metadata, not as a replacement for relational keys. Missing is not zero. Prefer restrictive deletes for immutable provenance.

## 6. Index strategy
Start with PK/unique indexes and indexes supporting actual FK joins/filtering. Test B-tree, composite, partial, GIN JSONB, BRIN, or PostGIS GiST only when query patterns justify them. For every index, document target query, measured benefit, storage/write cost, and keep/reject decision. Use `EXPLAIN (ANALYZE, BUFFERS)`.

## 7. Transactions and concurrency
- Keep file analysis outside long database transactions.
- Use atomic short transactions for registration/state changes.
- Use unique idempotency keys/checksums to control duplicate imports.
- Test rollback, concurrent duplicate registration, retry behavior, and state transitions.
- Choose isolation level to satisfy a documented invariant.
- Record failures reliably without leaving partial success state.

## 8. Advanced SQL catalogue
Include and test: end-to-end lineage joins; CTE-based cohort/quality summary; window-function ranking within comparable tasks; stale/failed imports and orphaned artifacts; version/checksum comparison; operational time aggregation; optional materialized view with refresh correctness tests.

## 9. Benchmark protocol
Each benchmark needs a question, baseline, variant, data scale, environment, warm-up/cache policy, repetitions, correctness check, raw timings, and query plan. Use synthetic metadata for controlled DBMS scale tests and label it clearly. Report median and spread, rows, buffer stats, and index/write trade-offs where relevant. Record neutral or negative results honestly.

## 10. Security and recovery
Use environment variables and ignored `.env`; commit `.env.example` only. Use parameterized SQL and least privilege. Separate application and migration credentials where practical. Keep source data/artifacts out of Git. Document migrations from empty state and backup/restore on a disposable database.

## 11. Scientific guardrails
Audit source, license, assay, subject/sample counts, coordinates, and label granularity. If labels are absent or inadequate, do exploratory spatial analysis rather than predictive claims. For supervised evaluation, group all regions/cells by subject in one split; fit preprocessing and feature selection only on training folds. Report class counts, suitable metrics, uncertainty where feasible, and limitations.
