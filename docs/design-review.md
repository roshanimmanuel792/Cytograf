# Design Review — OmniEvidence schema v1 (approved 2026-10-21)

Date: 2026-10-21. Scope: discovery and design only; no migrations or app code exist yet.

Detail lives in:
- `docs/er-diagram.md`, `docs/data-dictionary.md`: schema
- `docs/requirements-and-query-workloads.md`, `docs/sql-catalogue.md`: workloads and SQL
- `docs/benchmark-protocol.md`: benchmark plan
- `docs/dataset-audit.md`: the data
- `docs/design-validation/`: evidence

## 1. Evidence base
- **Dataset (GSE301720):** verified from GEO records and files. 8 patients, one 10x Visium FFPE section each, 4 Responder / 4 Non-Responder (patient-level), 19,047 in-tissue spots, 17,943 genes. NCBI places no restrictions on use (submitter IP claims are possible). **Scope decision: exploratory only.** There are 8 independent units, confounded by tissue site and possibly slide; the response criterion is unverified; and there is a possible sample-selection effect.
- **Design validated on a throwaway PostgreSQL 18.4 cluster** (not the user's service):
  - 27 tables, 31 FKs, 3 partial unique indexes and 6 triggers all created cleanly;
  - 13 catalogue queries ran as parameterized statements and returned the expected fixture results;
  - **22/22 constraint-violation tests** raised the expected SQLSTATE;
  - injected-failure rollback left no partial version;
  - the app role was denied UPDATE on metrics, DELETE on files and INSERT on audit rows.
- **Not measured:** any timing, plan shape at scale, index benefit, or concurrency behaviour. Those are B1–B7.

## 2. Storage boundary
| PostgreSQL (authoritative) | Files (`data/`, Git-ignored) |
|---|---|
| sources, datasets, versions, file manifests + SHA-256, import jobs | raw GEO files (MTX/TSV/CSV/JSON/PNG/JPG), immutable under `data/raw/` |
| subjects, samples, sections (with per-section spot counts), labels + vocabularies | processed AnnData `.h5ad` per section/merged, under `data/processed/` |
| pipeline versions, processing runs, artifact identities + checksums, feature-set definitions | spot × gene matrices, coordinates, images, neighbourhood graphs |
| experiments, splits, model configs, evaluation runs, metrics | (Zarr only if chunked out-of-core access becomes necessary; not needed at ~19k spots) |
| audit events, benchmark scenarios/runs/plans/measurements | benchmark CSV/JSON exports under `benchmarks/results/` |

**PostGIS: rejected for v1.** No workload runs a spatial predicate in SQL. Spot coordinates are a per-section pixel/array frame (not geographic), neighbourhoods are computed by Squidpy on the H5AD, and spots are not stored in SQL. The decision would be revisited only for a named cross-section spatial query, benchmarked against an in-memory KD-tree.

## 3. Major decisions and alternatives
| # | Decision | Alternatives considered | Why |
|---|---|---|---|
| D1 | Labels attach to **subjects** via `label_definitions` / `label_values` / `subject_labels`, scoped to a dataset version | a column on `subjects`; labels on samples or spots | Matches the audited granularity. A composite FK enforces the vocabulary. Provenance and verification date are kept, and a relabel becomes a new version |
| D2 | **Composite FKs carrying `dataset_version_id`** through splits, assignments, artifacts, feature sets, evaluation runs and labels | triggers; app-only checks; trusting joins | The DB itself rejects mixing versions (tested). Cost: one extra column per table and a transitive dependency, a deliberate 3NF exception with no update anomaly because keys are immutable and FK-locked |
| D3 | Leakage constraints in the schema: PK `(split, fold, subject)` + partial unique "tested once"; strategies restricted to subject-grouped | app-side checks only | Spot-level or double-tested splits become impossible to record |
| D4 | Lifecycle `pending → running → succeeded | failed` enforced by one shared **trigger**, plus row-level CHECKs for each state's required fields | PG enums + app logic; status history table | Illegal transitions and edits to terminal rows fail inside the DB (tested). Cost: logic lives in PL/pgSQL, covered by tests |
| D5 | **Idempotency by natural key:** `UNIQUE(dataset_id, content_checksum)` + `ON CONFLICT`; retries as new job rows under a **partial unique** `idempotency_key WHERE status <> 'failed'` | single job row reset on retry; SERIALIZABLE isolation | Keeps every failed attempt (audit) while allowing only one live/successful one. READ COMMITTED suffices because unique constraints arbitrate |
| D6 | **Audit by `SECURITY DEFINER` trigger**; app role has no INSERT on `audit_events`; actor = `session_user` | app-written audit rows; FK-typed audit per table | Audit can't be forged or skipped by the app. `entity_table/entity_id` is the one documented polymorphic reference (non-critical, append-only) |
| D7 | `metric_definitions` (direction) separate from `metrics`; `UNIQUE NULLS NOT DISTINCT` on metric identity; `n_subjects NOT NULL`; finite values and CI-contains-value checks | direction per row; nullable counts | Removes an update anomaly, prevents duplicate aggregates (PG ≥ 15), and forces every metric to state its independent-unit count |
| D8 | No `experiment_inputs` table: an evaluation run references exactly one feature set | polymorphic input table (in ARCHITECTURE.md §4) | Removes a polymorphic link and keeps the FK enforceable |
| D9 | Not in v1: spots table, slides table, file↔sample mapping, JSONB GIN indexes, materialized views | — | No named workload. Each is a nullable column or a later migration away |
| D10 | Indexes: baseline = PK/UNIQUE/partial-unique only; candidates I1a–c, I2, I3 adopted only through benchmarks B1–B4 | adding FK indexes everywhere up front | 20 of 31 FKs have no matching index (catalog check), but only the W13/W5/W6/W8 paths need one. Unmeasured indexes would be speculative write/storage cost |
| D11 | Migrations: Alembic with hand-written SQL (`op.execute`), no autogenerate; driver psycopg 3 | plain numbered SQL + runner; SQLAlchemy autogenerate | Versioned and reviewable DDL. Autogenerate misses partial indexes, triggers, `NULLS NOT DISTINCT` and grants |
| D12 | Three databases: registry, test (recreated per run) and synthetic benchmark. The benchmark DB sits on its own `initdb` cluster | one DB with schemas; Docker | Synthetic rows never touch the registry; the benchmark cluster can be restarted for PG-cold runs; no Docker needed (not installed) |

## 4. Transaction boundaries
Long work always happens **outside** transactions; each transaction is short and atomic:
1. **Import (W1):**
   - Outside any transaction: download, hash and validate.
   - T1: insert job `pending`.
   - T2: claim it with `UPDATE … SET status = 'running' … WHERE id = $1 AND status = 'pending' RETURNING`, so two workers can't both claim it.
   - T3: in one transaction, insert or reuse the version (`ON CONFLICT`), the files, subjects/samples/sections/labels, and mark the job `succeeded` (the audit row is written by the trigger in the same transaction).
   - If T3 fails, it rolls back completely and T4 marks the job `failed` with an error.
2. **Processing:** create and claim the run; compute outside; then one transaction registers the artifacts and feature sets and marks the run `succeeded`.
3. **Evaluation:** one transaction creates the run, split and assignments; train/evaluate outside; then one transaction inserts the metrics and marks the run `succeeded`.
4. **Isolation:** READ COMMITTED with constraints as arbiters. The one known trap: after `ON CONFLICT DO NOTHING`, a fallback `SELECT` in the *same* statement can return 0 rows under concurrency, so it is re-run as a new statement (tested in B5).

## 5. Risks
| Risk | Impact | Mitigation |
|---|---|---|
| Real data is tiny (8 subjects) | The DBMS performance story rests on synthetic data | Synthetic profiles labelled everywhere (`is_synthetic`, seed required by CHECK); real data used for correctness and lineage |
| Response definition, slide assignment and sample selection unverified | Even descriptive group contrasts may mislead | Exploratory scope; `definition_verified_on` NULL; `slide_key` NULL surfaced in Q5; open items in the audit |
| Composite-FK pattern is unfamiliar and repetitive | Mistakes in later migrations | Every pattern instance has a negative test; data dictionary documents each target UNIQUE |
| Trigger logic is hidden from application readers | Surprising errors | Shared single function; documented in the data dictionary; transition tests |
| Windows laptop: OS cache can't be dropped; background noise | Noisy, warm-biased timings | PG-cold/OS-warm labelling, medians + IQR, fixed parameter lists, pre-stated decision rule, environment snapshot |
| Missing packages (psycopg 3, alembic, anndata, scanpy, squidpy, h5py) | Setup needs network | Install into a project venv via `uv` at the start of Slice A |
| Unverified facts creeping into docs | Integrity of the report | All results so far are from fixtures; synthetic values are labelled; no timings are claimed |

## 6. Dependencies
PostgreSQL 18.4 binaries (present; the design uses PG ≥ 15 features). Python 3.12 + uv (present). To install: `psycopg[binary]` 3, `alembic`, `pytest` (present), later `anndata`/`scanpy`/`squidpy`/`h5py` for Phase 7. Network access to GEO for the full 427 MB download (Phase 3/7, not Slice A).

## 7. Questions that blocked implementation (resolved 2026-10-21)
Answers: schema approved; dev database = (a) project-local `initdb` cluster (`db/cluster.sh`, port 55433); `git init` approved.

1. **Approve the schema** in `docs/data-dictionary.md`, or name the changes.
2. **Where should the development database live?**
   - (a) a project-local cluster created with `initdb` (recommended): no credentials needed, disposable, and doesn't touch the existing service;
   - (b) the existing `postgresql-x64-18` service, which needs a role that can create databases, with its password in a local `.env`.
3. **Git:** may I run `git init` and add `.gitignore` (excluding `data/`, `.env`, `benchmarks/results/raw`, temp clusters) and `.env.example` before the first migration?

Defaults I will use unless you object (not blocking): D11 Alembic + psycopg 3; exploratory-only scope (a leave-one-patient-out methods demo is deferred to Phase 7 and needs separate approval).

## 8. Next implementation milestone: M2 Slice A (registry + scientific metadata)
1. Run `git init` and add `.gitignore` / `.env.example`. Create a project venv with `uv` and install `psycopg` 3, `alembic` and `pytest`.
2. Create the dev and test databases on the approved host (Q2), with an owner role and the `omnievidence_app` role.
3. Write the Alembic migration `0001`: the 11 registry/scientific tables, the shared trigger functions, the audit table and triggers, and grants. These come from §A–B of the data dictionary and match the validated sketch.
4. Load the deterministic GSE301720 metadata fixture.
5. Write pytest tests:
   - migration from empty and downgrade;
   - the constraint tests for these tables (a subset of the 22);
   - Q1, Q1b, Q2, Q5, Q6, Q9 and Q11 expected-result tests;
   - injected-failure rollback;
   - concurrent duplicate registration (2–8 threads).
6. Document the single test command in the README. Then update TASKS.md (M2) with only what was verified.

## 9. ML scope proposal (pending decision, 2026-10-21)
The user asked for more ML without making it the main focus. The constraint stays: 8 patients, labels per patient, so a responder classifier cannot be validated (each leave-one-patient-out fold tests one patient; the best possible permutation p-value with 4 vs 4 is 1/70).
Proposal, in priority order:
1. **Spot-level spatial task with patient-grouped evaluation.** Targets exist for every spot (~19k), and evaluation is leave-one-patient-out (8 folds). Example: predict a held-out gene program from (a) the spot's other genes vs (b) the same plus its spatial neighbours. This is the expression-only vs expression + spatial comparison, and it makes no clinical claim. The target and features must be disjoint gene sets so the target can't leak into the features. The exact target is chosen after QC (Phase 7).
2. **Unsupervised spatial domains** (clustering of neighbourhood-smoothed expression) with cross-patient stability. Descriptive.
3. **Responder classifier as a labelled negative control**: patient-level features, leave-one-patient-out, permutation test. It is reported as uninformative by design and exercises the lineage and metrics tables.
4. **Optional larger cohort**: a second dataset with more patients goes through its own Phase-0 audit before use. No candidate is named until it has been verified.

Schema impact: none for 1–3 (`experiments.label_definition_id` NULL already means "no subject label"; feature families `expression` / `expression_spatial` exist). Option 4 adds rows, not tables.

### Decision and results (2026-10-24)
The user approved proceeding; options 1 and 3 were implemented in `src/omnievidence/spatialrx.py` (code `e705141`). Lineage is registered in the dev registry: experiments 1 and 2, evaluation runs 1–3, 38 metrics.
- **Task A** (target: mean log-expression of CD3D, CD3E, CD2, CD8A, GZMA, GZMB, NKG7, PRF1, CCL5; 19,047 spots; 8 leave-one-patient-out folds):
  - Mean held-out Pearson r: 0.536 expression-only (95% patient-bootstrap CI 0.424–0.660) vs 0.547 with spatial neighbours (0.440–0.666).
  - Spatial context raised r in 6 of 8 patients (median +0.012). The CIs overlap almost completely, so this is **not** evidence of a real gain.
  - Held-out R² was **negative** for both (−0.235 and −0.219): the predictions follow the within-patient ordering but miss each patient's overall level.
- **Task C** (negative control): LOPO ROC AUC 0.250, permutation p = 0.511 (1,000 shuffles). Uninformative, as expected with 8 patients.
- Not done: option 2 (spatial domains), option 4 (larger cohort).
