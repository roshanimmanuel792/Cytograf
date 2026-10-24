# ER Diagram

Create the Mermaid ER diagram after completing the dataset audit and query-workload design. Keep this document synchronized with migrations.

Status: **proposed, awaiting approval** (2026-10-21). This diagram matches the DDL sketch validated on a throwaway PostgreSQL 18.4 cluster (`docs/design-validation/`). It is not yet a migration. Columns, types and constraints are in `docs/data-dictionary.md`; rationale is in `docs/design-review.md`.

Notation: only key columns are shown (PK, FK, UK). `UK` columns marked "(composite target)" exist so that child tables can use **composite foreign keys that carry `dataset_version_id`**. That is how the database guarantees an experiment never mixes rows from different dataset versions.

## 1. Registry and scientific metadata
```mermaid
erDiagram
    DATA_SOURCES ||--o{ DATASETS : publishes
    DATASETS ||--o{ DATASET_VERSIONS : "has versions"
    DATASETS ||--o{ IMPORT_JOBS : "import requested for"
    DATASET_VERSIONS |o--o{ IMPORT_JOBS : "produced by (set on success)"
    DATASET_VERSIONS ||--o{ DATASET_FILES : "manifest of"
    DATASET_VERSIONS ||--o{ SUBJECTS : describes
    SUBJECTS ||--|{ SAMPLES : provides
    SAMPLES ||--|{ TISSUE_SECTIONS : "cut into"
    DATASET_VERSIONS ||--o{ LABEL_DEFINITIONS : defines
    LABEL_DEFINITIONS ||--|{ LABEL_VALUES : allows
    SUBJECTS ||--o{ SUBJECT_LABELS : "labelled by"
    LABEL_DEFINITIONS ||--o{ SUBJECT_LABELS : "applies to"
    LABEL_VALUES ||--o{ SUBJECT_LABELS : "value of"

    DATA_SOURCES {
        bigint source_id PK
        text name UK
    }
    DATASETS {
        bigint dataset_id PK
        bigint source_id FK
        text accession "UK(source_id, accession)"
    }
    DATASET_VERSIONS {
        bigint dataset_version_id PK
        bigint dataset_id FK
        text content_checksum "UK(dataset_id, content_checksum)"
        text version_label "UK(dataset_id, version_label)"
    }
    DATASET_FILES {
        bigint dataset_file_id PK
        bigint dataset_version_id FK
        text relative_path "UK(dataset_version_id, relative_path)"
        text sha256
    }
    IMPORT_JOBS {
        bigint import_job_id PK
        bigint dataset_id FK
        bigint dataset_version_id FK "nullable; composite FK with dataset_id"
        text idempotency_key "partial UK where status <> failed"
        text status
    }
    SUBJECTS {
        bigint subject_id PK
        bigint dataset_version_id FK
        text subject_key "UK(dataset_version_id, subject_key)"
    }
    SAMPLES {
        bigint sample_id PK
        bigint subject_id FK
        text sample_key "UK(subject_id, sample_key)"
    }
    TISSUE_SECTIONS {
        bigint section_id PK
        bigint sample_id FK
        text section_key "UK(sample_id, section_key)"
        text slide_key "nullable = unknown"
    }
    LABEL_DEFINITIONS {
        bigint label_definition_id PK
        bigint dataset_version_id FK
        text name "UK(dataset_version_id, name)"
    }
    LABEL_VALUES {
        bigint label_definition_id PK,FK
        text value PK
    }
    SUBJECT_LABELS {
        bigint subject_id PK,FK
        bigint label_definition_id PK,FK
        bigint dataset_version_id FK "composite FKs"
        text value FK
    }
```

## 2. Provenance and experiments
```mermaid
erDiagram
    DATASET_VERSIONS ||--o{ PROCESSING_RUNS : "input of"
    PIPELINE_VERSIONS ||--o{ PROCESSING_RUNS : executes
    PROCESSING_RUNS ||--o{ ARTIFACTS : produces
    ARTIFACTS ||--o{ FEATURE_SETS : materialises
    DATASET_VERSIONS ||--o{ EXPERIMENTS : "studied in"
    LABEL_DEFINITIONS |o--o{ EXPERIMENTS : "target (NULL = exploratory)"
    EXPERIMENTS ||--o{ SPLITS : uses
    SPLITS ||--|{ SPLIT_ASSIGNMENTS : contains
    SUBJECTS ||--o{ SPLIT_ASSIGNMENTS : "assigned in"
    EXPERIMENTS ||--o{ EVALUATION_RUNS : evaluates
    SPLITS ||--o{ EVALUATION_RUNS : "evaluated on"
    MODEL_CONFIGS ||--o{ EVALUATION_RUNS : configures
    FEATURE_SETS ||--o{ EVALUATION_RUNS : "features for"
    EVALUATION_RUNS ||--o{ METRICS : records
    METRIC_DEFINITIONS ||--o{ METRICS : defines

    PIPELINE_VERSIONS {
        bigint pipeline_version_id PK
        text pipeline_name "UK(pipeline_name, version)"
    }
    PROCESSING_RUNS {
        bigint processing_run_id PK
        bigint pipeline_version_id FK
        bigint dataset_version_id FK "UK(processing_run_id, dataset_version_id) composite target"
        text status
    }
    ARTIFACTS {
        bigint artifact_id PK
        bigint processing_run_id FK
        bigint dataset_version_id FK "composite FK to processing_runs"
        text uri "UK(processing_run_id, uri)"
    }
    FEATURE_SETS {
        bigint feature_set_id PK
        bigint artifact_id FK
        bigint dataset_version_id FK "composite FK to artifacts"
        text feature_family "UK(artifact_id, feature_family, version)"
    }
    EXPERIMENTS {
        bigint experiment_id PK
        text name UK
        bigint dataset_version_id FK
        bigint label_definition_id FK "nullable; composite FK"
    }
    SPLITS {
        bigint split_id PK
        bigint experiment_id FK
        bigint dataset_version_id FK "composite FK to experiments"
        text strategy
    }
    SPLIT_ASSIGNMENTS {
        bigint split_id PK,FK
        int fold PK
        bigint subject_id PK,FK
        bigint dataset_version_id FK "composite FKs to splits and subjects"
        text partition "partial UK(split_id, subject_id) where test"
    }
    MODEL_CONFIGS {
        bigint model_config_id PK
        text config_hash UK
    }
    EVALUATION_RUNS {
        bigint evaluation_run_id PK
        bigint experiment_id FK
        bigint split_id FK "composite FK (split_id, experiment_id)"
        bigint model_config_id FK
        bigint feature_set_id FK "composite FK (feature_set_id, dataset_version_id)"
        text status
    }
    METRIC_DEFINITIONS {
        text metric_name PK
        boolean higher_is_better
    }
    METRICS {
        bigint metric_id PK
        bigint evaluation_run_id FK
        text metric_name FK
        int fold "UK NULLS NOT DISTINCT(run, metric, partition, fold)"
        int n_subjects
    }
```

## 3. Audit and benchmarks
```mermaid
erDiagram
    BENCHMARK_SCENARIOS ||--o{ BENCHMARK_RUNS : defines
    BENCHMARK_RUNS ||--|{ BENCHMARK_PLANS : "one plan per variant"
    BENCHMARK_PLANS ||--|{ BENCHMARK_MEASUREMENTS : "timed repetitions"

    AUDIT_EVENTS {
        bigint audit_event_id PK
        text entity_table "polymorphic by design"
        bigint entity_id
    }
    BENCHMARK_SCENARIOS {
        bigint benchmark_scenario_id PK
        text name "UK(name, version)"
    }
    BENCHMARK_RUNS {
        bigint benchmark_run_id PK
        bigint benchmark_scenario_id FK
        boolean is_synthetic
    }
    BENCHMARK_PLANS {
        bigint benchmark_run_id PK,FK
        text variant PK
        jsonb plan
    }
    BENCHMARK_MEASUREMENTS {
        bigint benchmark_run_id PK,FK
        text variant PK,FK
        int repetition PK
    }
```

`AUDIT_EVENTS` has no FK on purpose. It is written by a `SECURITY DEFINER` trigger on the three lifecycle tables (`import_jobs`, `processing_runs`, `evaluation_runs`) and must describe rows of any table. This is the single documented exception to the "no polymorphic reference for critical relations" rule.

## 4. Invariants the diagram encodes
| Invariant | Mechanism |
|---|---|
| A subject's label value is from its definition's vocabulary | FK `subject_labels(label_definition_id, value)` → `label_values` |
| A label and its subject belong to the same dataset version | two composite FKs on `subject_labels` carrying `dataset_version_id` |
| Every split subject belongs to the experiment's dataset version | composite FKs `split_assignments` → `splits`, `subjects` |
| A subject is in one partition per fold, and tested at most once per split | PK `(split_id, fold, subject_id)` + partial unique index `WHERE partition = 'test'` |
| An evaluation uses features from the experiment's dataset version | composite FKs on `evaluation_runs` |
| An import job's version belongs to the job's dataset | composite FK `(dataset_version_id, dataset_id)` |
| Provenance is never deleted from under a result | `ON DELETE RESTRICT` everywhere except benchmark plans/measurements |
