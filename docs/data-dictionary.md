# Data Dictionary

This is a template to complete alongside the approved schema and migrations.

For every table, document:
- Purpose and lifecycle.
- Primary key and candidate keys.
- Each column: SQL type, nullability, default, description.
- Foreign keys and delete/update behavior.
- Unique/check constraints.
- Functional dependencies and normalization rationale.
- Expected row volume and write pattern.
- Main queries using the table.
- Indexes and why each exists.
- Retention/immutability policy.

Status: **proposed, awaiting approval** (2026-10-21). This is the reviewed design, validated as a DDL sketch on a throwaway PostgreSQL 18.4 cluster: 31 FKs, 22/22 constraint-violation tests passed, and 13 catalogue queries returned the expected fixture results (`docs/design-validation/`). It becomes authoritative once the first migration implements it, and must stay in sync with migrations afterwards.

## Conventions (apply to every table)
- **Surrogate PK** `<table>_id bigint GENERATED ALWAYS AS IDENTITY`. Natural keys are enforced as `UNIQUE` (= candidate keys, **CK**).
- **NOT NULL by default.** A nullable column always means "unknown / not applicable", never a sentinel. *Missing is not zero.*
- `timestamptz` for all times. Sessions run with `TimeZone = 'UTC'`.
- `sha256`, `content_checksum`, `config_hash`: `text CHECK (~ '^[0-9a-f]{64}$')`. `code_revision`: `CHECK (~ '^[0-9a-f]{7,40}$')`.
- Status columns are `text` with a `CHECK` vocabulary (not enums, which are awkward to alter in migrations). The lifecycle is `pending → running → succeeded | failed`, enforced by the shared trigger `enforce_status_transition()`; terminal rows cannot change.
- FKs are `ON DELETE RESTRICT` (no `ON UPDATE` cascade: keys are immutable identities). The exception is benchmark plans and measurements, which `CASCADE` from their run.
- `jsonb` only for validated configuration, environment or source metadata. No query filters on JSONB, so there are no GIN indexes.
- **Composite-FK pattern:** child tables in one experiment's lineage carry `dataset_version_id`, and reference `(parent_id, dataset_version_id)` on a parent `UNIQUE` that exists for this purpose. See *Normalization* in each table and `docs/design-review.md` §3.
- Volumes: **real** = GSE301720 as audited. **Synthetic** = benchmark scale profiles in `docs/benchmark-protocol.md`.

---

## A. Registry

### `data_sources`
- **Purpose/lifecycle:** a public repository (e.g. NCBI GEO). Insert once; rarely changed.
- **Columns:** `name text` (CK); `base_url text`; `terms_ref text NULL` (URL of the terms read); `terms_verified_on date NULL` (NULL = terms not verified); `created_at timestamptz DEFAULT now()`.
- **FDs:** `source_id → all`; `name → all`. BCNF.
- **Volume:** real 1; synthetic ≤ 10.
- **Queries:** W1, W3.
- **Indexes:** PK, UNIQUE(name).
- **Retention:** permanent.

### `datasets`
- **Purpose/lifecycle:** one accession within a source. Insert once.
- **Columns:** `source_id bigint FK→data_sources`; `accession text`; `title text`; `summary text NULL`; `created_at`.
- **Keys:** CK `(source_id, accession)`.
- **FDs:** `{source_id, accession} → title, summary`. BCNF.
- **Volume:** real 1; synthetic 10³.
- **Queries:** W1, W2 (lookup by accession), W3.
- **Indexes:** PK, UNIQUE(source_id, accession). W2 filters by `accession` alone; that's acceptable at this volume, revisit only if measured.
- **Retention:** permanent.

### `dataset_versions`
- **Purpose/lifecycle:** an immutable content snapshot of a dataset, identified by its manifest checksum. Inserted in the same transaction as its `dataset_files`; never updated.
- **Columns:**
  - `dataset_id bigint FK→datasets`;
  - `version_label text`;
  - `content_checksum text`: SHA-256 of the canonical manifest. Lines are `relative_path TAB sha256 LF`, sorted bytewise (`COLLATE "C"`, which is locale-independent). It can be recomputed in SQL (catalogue Q1b);
  - `validation_summary jsonb DEFAULT '{}'`;
  - `registered_at timestamptz DEFAULT now()`.
- **Keys:** CK `(dataset_id, content_checksum)` (the **idempotency key** of W1); CK `(dataset_id, version_label)`; UNIQUE `(dataset_version_id, dataset_id)` (composite target for `import_jobs`).
- **FDs:** `version_id → dataset_id, version_label, content_checksum, …`; `{dataset_id, content_checksum} → version_id`. BCNF.
- **Not stored:** file count and total bytes. They derive from `dataset_files` (Q1b), and storing them would create a derivable-data anomaly.
- **Volume:** real 1; synthetic 10⁴.
- **Queries:** W1, W3, W7, W13.
- **Indexes:** PK + 3 UNIQUE.
- **Retention:** permanent, immutable. The app role has no UPDATE/DELETE.

### `dataset_files`
- **Purpose/lifecycle:** the file manifest of a version. Insert-only.
- **Columns:**
  - `dataset_version_id FK`;
  - `relative_path text`: `CHECK` rejects empty strings, leading `/`, backslashes and `..` segments (path traversal at the trust boundary);
  - `role text CHECK IN (matrix, barcodes, features, positions, scalefactors, image, archive, other)`;
  - `format text`;
  - `sha256 text`;
  - `byte_size bigint CHECK ≥ 0`.
- **Keys:** CK `(dataset_version_id, relative_path)`.
- **FDs:** `{version, relative_path} → role, format, sha256, byte_size`. BCNF.
- **Volume:** real 73 (GSE301720: 8 × 9 per-sample files + archive; the validation fixture uses the 25 small files actually downloaded) → synthetic 10⁶.
- **Queries:** W1 (Q1b), W7 (Q9), W11.
- **Indexes:** UNIQUE(version, path), which also serves the FK and the W7 per-version scans. Candidate I6 on `(sha256)` is for cross-version duplicate-content lookup and is not adopted until measured.
- **Retention:** permanent, immutable.

### `import_jobs`
- **Purpose/lifecycle:** one attempt to import a dataset. Lifecycle `pending → running → succeeded | failed`. Retries are new rows with the same `idempotency_key`.
- **Columns:**
  - `dataset_id FK`;
  - `idempotency_key text`;
  - `status text DEFAULT 'pending'`;
  - `dataset_version_id bigint NULL`: set on success;
  - `requested_at`, `started_at NULL`, `finished_at NULL`;
  - `error_summary text NULL`.
- **Constraints:**
  - `(status = 'pending') = (started_at IS NULL)`;
  - `(status ∈ terminal) = (finished_at IS NOT NULL)`;
  - `succeeded ⇒ dataset_version_id NOT NULL`;
  - `failed ⇒ error_summary NOT NULL`;
  - `finished_at ≥ started_at`.
- **FKs:** composite `(dataset_version_id, dataset_id) → dataset_versions`, so a job cannot point at another dataset's version. It is MATCH SIMPLE, so it is skipped while the version is NULL.
- **Keys:** **partial unique** `(idempotency_key) WHERE status <> 'failed'`: any number of failed attempts, but at most one live or successful one.
- **FDs:** `import_job_id → all`. BCNF. (`idempotency_key` is not a key by design.)
- **Volume:** real ~1–3; synthetic 10⁵–10⁶, with ≤ 1% non-terminal.
- **Queries:** W2 (Q2), W6 (Q8), W8, W10.
- **Indexes:** PK, the partial unique index. **Candidate I2:** partial `(started_at) WHERE status IN ('pending','running')` for W6. Trade-off: updates to `status` are not HOT, because the column appears in the index predicate.
- **Triggers:** `enforce_status_transition` (BEFORE UPDATE); `audit_status` (AFTER INSERT/UPDATE OF status).
- **Retention:** permanent; the app may update only `status` and its timestamps.

## B. Scientific metadata

### `subjects`
- **Purpose:** a pseudonymous independent unit (patient) within a dataset version. Insert-only.
- **Columns:** `dataset_version_id FK`; `subject_key text`; `metadata jsonb DEFAULT '{}'`. For GSE301720, `subject_key = 'P-' || GSM`: the series asserts 1 sample per patient, and GEO gives no patient ID.
- **Keys:** CK `(dataset_version_id, subject_key)`; UNIQUE `(subject_id, dataset_version_id)` (composite target).
- **FDs:** `subject_id → dataset_version_id, subject_key`. BCNF.
- **Volume:** real 8; synthetic 10⁵.
- **Queries:** W4 (Q5), W15 (Q6), split construction.
- **Indexes:** PK + UNIQUEs.
- **Retention:** immutable.

### `samples`
- **Columns:** `subject_id FK`; `sample_key text` (GEO title); `source_accession text NULL` (GSM); `tissue_site text`.
- **Keys:** CK `(subject_id, sample_key)`.
- **FDs:** `sample_id → subject_id, sample_key, source_accession, tissue_site`. BCNF. `tissue_site` is a sample attribute, since site can differ between samples of one subject.
- **Volume:** real 8.
- **Queries:** Q5, Q6.
- **Retention:** immutable.

### `tissue_sections`
- **Columns:**
  - `sample_id FK`;
  - `section_key text`;
  - `slide_key text NULL`: NULL = unknown, which is the case for all of GSE301720. The cohort query reports `n_slide_unknown` so the batch gap is visible;
  - `coordinate_system text` (e.g. `visium_v1_array`);
  - `n_spots_in_tissue int NULL CHECK ≥ 0`: a summary taken from the barcodes file at ingestion.
- **Keys:** CK `(sample_id, section_key)`.
- **FDs:** BCNF.
- **Design note:** there is no `slides` table until a workload needs slide attributes; a nullable key suffices.
- **Volume:** real 8 (19,047 spots summarised; spot rows are **not** stored).
- **Retention:** immutable.

### `label_definitions`
- **Purpose:** a named outcome/label within a dataset version, with its provenance.
- **Columns:**
  - `dataset_version_id FK`;
  - `name text`;
  - `granularity text CHECK = 'subject'`: only patient-level labels are supported, matching the audit;
  - `source_field text`: the exact source field, e.g. the GEO characteristics key;
  - `definition_text text NULL`;
  - `definition_verified_on date NULL`: NULL for GSE301720, because the response criterion is unverified.
- **Keys:** CK `(dataset_version_id, name)`; UNIQUE `(label_definition_id, dataset_version_id)` (composite target).
- **Rationale:** labels are scoped to a *version*, so a corrected label set is a new version and never an in-place edit.
- **Retention:** immutable.

### `label_values`
- **Purpose:** the allowed vocabulary of a definition.
- **Keys:** PK `(label_definition_id, value)`.
- **Rationale:** a table rather than a `CHECK` list, because each vocabulary belongs to its definition (data, not schema).

### `subject_labels`
- **Columns:** `subject_id`, `label_definition_id`, `dataset_version_id`, `value`.
- **Keys:** PK `(subject_id, label_definition_id)`, one value per subject per label.
- **FKs:**
  - `(subject_id, dataset_version_id) → subjects`;
  - `(label_definition_id, dataset_version_id) → label_definitions`;
  - `(label_definition_id, value) → label_values`.
- **FDs:** `{subject_id, label_definition_id} → value`. The copied `dataset_version_id` is determined by `subject_id` (a transitive dependency, so strictly not 3NF). It is accepted because the composite FKs force it to equal both parents' value and keys are immutable, so no update anomaly is possible.
- **Volume:** real 8 (4 Responder, 4 Non-Responder).
- **Queries:** Q5, Q6, experiment targets.
- **Retention:** immutable.

## C. Provenance

### `pipeline_versions`
- **Columns:** `pipeline_name text`; `version text`; `code_revision text`; `environment jsonb`.
- **Keys:** CK `(pipeline_name, version)`.
- **FDs:** `{name, version} → code_revision, environment`. BCNF.
- **Volume:** tens.
- **Retention:** immutable.

### `processing_runs`
- **Purpose:** one execution of a pipeline version on one dataset version. Same lifecycle and checks as `import_jobs` (minus the version-on-success rule).
- **Columns:**
  - `pipeline_version_id FK`, `dataset_version_id FK`;
  - `config jsonb`, `config_hash text`;
  - `status`, `requested_at`, `started_at NULL`, `finished_at NULL`;
  - `log_ref text NULL`, `error_summary text NULL`.
- **Keys:** UNIQUE `(processing_run_id, dataset_version_id)` (composite target).
- **FDs:** `processing_run_id → all`. `config_hash` is a function of `config`, kept because it is the cross-run identity used for comparisons; it is verified at insert by the app and in tests.
- **Volume:** real few; synthetic 10⁵–10⁶.
- **Queries:** W3, W6, W8 (Q10), W13.
- **Indexes:** **candidate I1c** `(dataset_version_id)`, the first hop of W13 (currently unindexed; see §Index candidates). **Candidate I3:** BRIN vs B-tree on `(started_at)` for W8.
- **Triggers:** transition + audit.

### `artifacts`
- **Purpose:** a derived file (e.g. `.h5ad`) produced by a run. Large arrays live in the file; this row holds its identity.
- **Columns:** `processing_run_id`, `dataset_version_id`; `artifact_type text`; `uri text`; `format text`; `sha256 text`; `byte_size bigint ≥ 0`; `created_at`.
- **Keys:** UNIQUE `(processing_run_id, uri)`; UNIQUE `(artifact_id, dataset_version_id)` (composite target).
- **FKs:** composite `(processing_run_id, dataset_version_id) → processing_runs`.
- **FDs:** `artifact_id → all`. The copied `dataset_version_id` is transitive via the run and accepted (composite-FK pattern).
- **Rule:** artifacts are registered in the same transaction that marks their run `succeeded`. Q8 flags violations.
- **Indexes:** the UNIQUE on `(processing_run_id, uri)` already serves the W13 join on `processing_run_id`.
- **Retention:** immutable; files are kept while referenced.

### `feature_sets`
- **Columns:**
  - `artifact_id`, `dataset_version_id`;
  - `feature_family text CHECK IN (expression, expression_spatial)`;
  - `version int ≥ 1`;
  - `definition jsonb`;
  - `n_features int > 0`.
- **Keys:** UNIQUE `(artifact_id, feature_family, version)`; UNIQUE `(feature_set_id, dataset_version_id)` (composite target).
- **FKs:** composite → `artifacts`.
- **Indexes:** the UNIQUE leading on `artifact_id` serves W13.
- **Retention:** immutable.

## D. Experiments

### `experiments`
- **Columns:**
  - `name text` (CK);
  - `dataset_version_id FK`;
  - `label_definition_id bigint NULL`: NULL = exploratory, no prediction target;
  - `task_definition text`;
  - `created_at`.
- **FKs:** composite `(label_definition_id, dataset_version_id) → label_definitions`, so the target must come from the same version.
- **Keys:** UNIQUE `(experiment_id, dataset_version_id)` (composite target).
- **Volume:** real few; synthetic 10³.

### `splits`
- **Columns:**
  - `experiment_id`, `dataset_version_id`;
  - `strategy text CHECK IN (leave_one_subject_out, group_kfold)`: subject-grouped strategies only, so no spot-level split can be recorded;
  - `n_folds int ≥ 2`;
  - `seed int NULL`;
  - `config jsonb`.
- **FKs:** composite → `experiments`.
- **Keys:** UNIQUE `(split_id, dataset_version_id)`, `(split_id, experiment_id)` (composite targets).

### `split_assignments`
- **Columns:** `split_id`, `dataset_version_id`, `fold int ≥ 0`, `subject_id`, `partition text CHECK IN (train, validation, test)`.
- **Keys:** PK `(split_id, fold, subject_id)`: one partition per subject per fold, so the same subject cannot be in train and test within a fold. **Partial UNIQUE** `(split_id, subject_id) WHERE partition = 'test'`: each subject is held out at most once.
- **FKs:** composite → `splits`, → `subjects`, so a subject from another dataset version is rejected.
- **Not enforced by constraints:** `fold < n_folds`, and every subject tested exactly once. These are cross-row/cross-table rules checked by catalogue query Q13 in tests; a trigger would add little.
- **Volume:** real 8 folds × 8 = 64; synthetic 10⁶.

### `model_configs`
- **Columns:** `family text`; `config jsonb`; `config_hash text` (CK).
- **FDs:** `config_hash → config` (hash identity).

### `evaluation_runs`
- **Purpose:** one model × feature set × split evaluation. Same lifecycle as processing runs.
- **Columns:** `experiment_id`, `split_id`, `model_config_id FK`, `feature_set_id`, `dataset_version_id`, `code_revision`, `environment jsonb`, `status`, timestamps, `error_summary NULL`.
- **FKs:** composite `(experiment_id, dataset_version_id)`, `(split_id, experiment_id)`, `(feature_set_id, dataset_version_id)`. Together these force the split to belong to the experiment and the features to come from the experiment's version.
- **Keys:** **partial UNIQUE** `(split_id, model_config_id, feature_set_id, code_revision) WHERE status <> 'failed'` (the same idempotency pattern as imports).
- **Indexes:** **candidates I1a** `(feature_set_id)` and **I1b** `(experiment_id)` for W13/W5 (unindexed today).
- **Volume:** synthetic 10⁵.

### `metric_definitions`
- **Columns:** `metric_name text PK`; `higher_is_better boolean`; `description text`.
- **Rationale:** `metric_name → higher_is_better` would repeat on every metric row and allow conflicting directions; storing it here removes that update anomaly. Q7 ranks using it.

### `metrics`
- **Purpose:** one value per (run, metric, partition, fold). Insert-only.
- **Columns:**
  - `evaluation_run_id FK`, `metric_name FK`;
  - `partition text CHECK`;
  - `fold int NULL ≥ 0`: NULL = aggregate over folds;
  - `value double precision`: `CHECK value > '-Infinity' AND value < 'Infinity'`, which also rejects NaN;
  - `ci_low`, `ci_high`, `ci_method NULL`: all-or-nothing, and the interval must contain the value;
  - `n_subjects int ≥ 1 NOT NULL`: every metric states its count of independent units;
  - `n_observations int NULL ≥ n_subjects`.
- **Keys:** `UNIQUE NULLS NOT DISTINCT (evaluation_run_id, metric_name, partition, fold)`. This needs PostgreSQL 15+; without it, two "aggregate" rows with `fold IS NULL` would both be allowed.
- **FDs:** that key → value, CI, counts. BCNF.
- **Volume:** synthetic 10⁶ (the B1 scale driver).
- **Queries:** W3, W5, W13.
- **Indexes:** the UNIQUE leading on `evaluation_run_id` serves the W3/W13 join.
- **Retention:** immutable for the app role. A correction is a new evaluation run.

## E. Audit and benchmarks

### `audit_events`
- **Columns:**
  - `event_time timestamptz DEFAULT clock_timestamp()`;
  - `actor text` (`session_user`, which the app cannot spoof);
  - `action text` (`status:<state>` or `insert`);
  - `entity_table text`, `entity_id bigint NULL` (NULL only for a batch `insert`; CHECK `entity_id IS NOT NULL OR action = 'insert'`, 0006);
  - `correlation_id uuid NULL`;
  - `details jsonb`: status events `{"from": "pending", "role": "omnievidence_app"}`; inserts `{"rows": n, "first_id", "last_id", "role"}`. `role` is the `SET ROLE` role (`current_setting('role')`, `none` if none), since `actor` is the login user.
- **Integrity:** polymorphic by design (no FK; documented exception). It is written only by the `SECURITY DEFINER` triggers `audit_status()` (row-level, status of jobs/runs) and `audit_insert()` (statement-level, every INSERT into the 19 registry, scientific and provenance tables; 0006). The app role has **no INSERT** and no EXECUTE, so it cannot forge rows.
- **Volume:** about 3 rows per job/run, plus one row per INSERT statement (a 10⁶-row bulk insert is one row). Benchmark tables are not audited (SYNTHETIC measurements).
- **Queries:** W14 (Q11 LAG history, Q12 rollup).
- **Indexes:** PK only. Candidate `(entity_table, entity_id)` only if Q11 is measured slow.
- **Retention:** append-only.

### `benchmark_scenarios`
- **Columns:** `name`, `version int ≥ 1` (CK name+version); `workload_id text` (W-number); `question text`.

### `benchmark_runs`
- **Columns:** `scenario FK`, `scale_profile`, `is_synthetic boolean NOT NULL`, `generator_seed int NULL`, `schema_revision`, `pg_version`, `environment jsonb` (hardware + `pg_settings` snapshot), `cache_protocol`, `warmup_count ≥ 0`, `repetitions ≥ 1`, `started_at`.
- **Constraints:** `is_synthetic ⇒ generator_seed NOT NULL`, so synthetic data is always reproducible.

### `benchmark_plans`
- **Keys:** PK `(benchmark_run_id, variant)`.
- **Columns:** `index_ddl text NULL`; `plan jsonb` (`EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`); `result_checksum text` (md5 of the ordered result, for correctness).
- **FKs:** → runs, `CASCADE`.

### `benchmark_measurements`
- **Keys:** PK `(run, variant, repetition ≥ 1)`.
- **Columns:** `elapsed_ms ≥ 0`; `rows_returned ≥ 0`; `shared_hit_blocks`, `shared_read_blocks`; `correctness_passed boolean NOT NULL`.
- **FKs:** `(run, variant) → benchmark_plans` `CASCADE`, so no timing can exist without its plan.

---

## Indexes (benchmarked 2026-10-24; adopted ones are in migration 0003)
**Outcome** (`benchmarks/reports/2026-10-24-index-benchmarks.md`, profile M): I1a–c **adopted** (B1, 829 → 301 ms); I2 **adopted** (B3, as fast as a full B-tree at 1% of its size); I3 BRIN **rejected** in favour of plain B-trees on `processing_runs(started_at)` and `evaluation_runs(started_at)` (B4: the B-tree was fastest in both layouts, and BRIN fell to 1.5× baseline when rows were not time-ordered). I6 stays deferred.

Original candidates:
Baseline = PK + UNIQUE + partial unique indexes above. A catalog check on the sketch found **20 of 31 FKs without an index matching their full column list**. Most are harmless: provenance is never deleted, so parent-side RESTRICT checks are rare, and many joins use only a leading column that a UNIQUE already covers. The candidates below are the ones a named workload actually needs:

| ID | Definition | Workload | Expected benefit (hypothesis) | Cost to measure | Benchmark |
|---|---|---|---|---|---|
| I1a | `evaluation_runs (feature_set_id)` | W13 reverse lineage | index lookup instead of seq scan on the feature_set → run hop | index size; insert cost per run | B1 |
| I1b | `evaluation_runs (experiment_id)` | W5, W13 | per-experiment ranking and impact without full scan | same | B1 |
| I1c | `processing_runs (dataset_version_id)` | W13 first hop | same | same | B1 |
| I2 | `import_jobs (started_at) WHERE status IN ('pending','running')` | W6 stale jobs | tiny index (only non-terminal rows) vs a full scan of a terminal-dominated table | status updates become non-HOT | B3 (vs full B-tree `(status, started_at)` and none) |
| I3 | `processing_runs USING brin (started_at)` | W8 time windows | small index on append-ordered data | effectiveness depends on physical correlation | B4 (vs B-tree and none; ordered and shuffled loads) |
| I6 | `dataset_files (sha256)` | cross-version duplicate content | point lookup | 64-char key: large index | deferred until a workload asks |
| — | GIN on JSONB | none | **rejected:** no query filters on JSONB | — | — |

## Roles and privileges (migrations 0001, 0002, 0004, 0005; decision D13)
Both roles are NOLOGIN. Clients log in, then `SET ROLE`. `ingest` and `spatialrx` use the app role; the site export uses the reader role.

| Role | Privileges | Not allowed |
|---|---|---|
| `omnievidence_app` | SELECT and INSERT on every registry, scientific, provenance, experiment and benchmark table. UPDATE only on lifecycle columns: `import_jobs (status, started_at, finished_at, error_summary, dataset_version_id)`, `processing_runs (status, started_at, finished_at, error_summary, log_ref)`, `evaluation_runs (status, started_at, finished_at, error_summary)`. SELECT on `audit_events` | Any DELETE. UPDATE of any other column (provenance is append-only, including `pipeline_versions`). INSERT on `audit_events` (written only by the `SECURITY DEFINER` trigger). EXECUTE on the trigger functions |
| `omnievidence_reader` | SELECT on all tables | Any write |
| `omnievidence_console` (LOGIN, 0005) | Nothing of its own (NOINHERIT); may `SET ROLE` to the reader or app role | Everything else: the live query console logs in as this role, so typed SQL cannot `RESET ROLE` back to a superuser |

Tested in `tests/db/test_constraints.py` (`TestAppRole`, `TestReaderRole`). Backup and restore carry the GRANTs. The roles themselves are cluster-wide and are created by migrations 0001 and 0004 (D14).
