# OmniEvidence + SpatialRx: technical report

*2026-10-27. All numbers are measured in this repository. Synthetic benchmark data is labelled SYNTHETIC; nothing here is a clinical finding.*

## 1. Summary
OmniEvidence is a PostgreSQL 18 registry that records where every research result came from: dataset version → file checksums → processing run → artifact → feature set → split → model configuration → code revision → metric. The registry enforces this lineage with keys, composite foreign keys, CHECK constraints, triggers and least-privilege roles. Its contribution is the relational design and its measured behaviour: integrity, transactions, concurrency, auditing, recovery and query performance. SpatialRx is the scientific workload: a public 10x Visium head-and-neck cancer dataset (GSE301720, 8 patients, 19,047 spots), analysed with leakage-safe, patient-grouped evaluation. The science is **exploratory by design**. Eight patients and an undefined response label cannot support a predictive claim, and the report says so rather than overstating it.

| Area | Result |
|---|---|
| Schema | 27 tables, 7 hand-written SQL migrations, every invariant a constraint or trigger |
| Tests | 94 tests (constraints, privileges, concurrency, backup, queries, API, console, ingest) run on every push by GitHub Actions against a fresh PostgreSQL 18 |
| Benchmarks | B1–B5 at profiles S/M; B1–B4 also at L (10⁷ metrics) and PG-cold at M (§6) |
| Recovery | Backup restored onto a brand-new cluster: 28/28 tables identical (drill, §7) |
| Security | 4 roles; two vulnerabilities found by testing and fixed (§5.3) |

## 2. Problem
Research results get separated from their inputs. A metric in a notebook rarely says which data checksum, configuration, split and code produced it. When a dataset version turns out to be faulty, nobody can list what was derived from it. ML on small cohorts adds a second failure: regions from one patient leak into both training and test sets. OmniEvidence makes those failures **unrepresentable** in the database instead of relying on discipline.

## 3. Data and eligibility (`docs/dataset-audit.md`)
- GSE301720: 10x Visium FFPE, 8 head-and-neck cancer patients (4 Responder / 4 Non-Responder to immune checkpoint blockade), one section each, 19,047 in-tissue spots. 74 files (855 MB) were registered, and all 25 audited SHA-256 values match.
- The response label exists, but **its criterion is not stated** in the paper, the preprint, GEO or the authors' code. It is only in a supplement that cannot be fetched programmatically (PMC bot check; not open access on Europe PMC). Also unknown: slide assignment (2 slides × 4 sections) and why 3 profiled samples were not deposited.
- A second-dataset candidate was audited: the same study's CosMx data on Dryad (23–24 patients). **Its files contain no response labels**, so it was not ingested.
- **Decision:** exploratory only. Supervised response prediction would be a demonstration, never evidence.

## 4. Database design
- **Normalization:** 3NF/BCNF with one documented exception (D2): `dataset_version_id` is carried through splits, assignments, artifacts, feature sets, evaluation runs and labels, so that **composite foreign keys** stop any row from mixing two dataset versions. It is a transitive dependency without an update anomaly, because those keys are immutable and FK-locked. Functional dependencies and keys per table are in `docs/data-dictionary.md`.
- **Leakage in the schema (D3):** PK `(split, fold, subject)` prevents a subject from being in train and test of the same fold; a partial unique index enforces "tested at most once per split"; split strategies are limited to subject-grouped ones.
- **Lifecycle (D4):** `pending → running → succeeded | failed`, enforced by one trigger; terminal rows are immutable; CHECKs require per-state fields (a failed run must carry an error, a finished one an end time).
- **Idempotency (D5):** `UNIQUE (dataset_id, content_checksum)` + `ON CONFLICT`; retries are new job rows under a partial unique `idempotency_key WHERE status <> 'failed'`, so every failed attempt stays for audit.
- **Metrics (D7):** `UNIQUE NULLS NOT DISTINCT` on the metric identity; finite values only; a confidence interval must contain its value; every metric states its independent-unit count (`n_subjects`).
- **Storage boundary:** expression matrices stay in H5AD. SQL stores manifests, checksums and summaries, never one row per matrix value.

## 5. Integrity, transactions and security
### 5.1 Transactions and concurrency
Registration is one short transaction; hashing, parsing and ML happen before any transaction opens. **B5** (`benchmarks/reports/2026-10-27-b5-concurrency.md`) ran 2–16 sessions registering the same content in lock-step, 1,000 rounds each. Both strategies always ended with exactly one version per checksum, because the UNIQUE constraint arbitrates. The naive check-then-insert turned **14,530 of 16,000** registrations at 16 sessions into `unique_violation` errors; `ON CONFLICT` produced none. Latency was faster only at 8 sessions (7.47 → 5.18 ms median, IQRs disjoint) and neutral otherwise. Under READ COMMITTED, 61% of losers still needed a second `SELECT`, because the statement's snapshot predates the winner's commit (D15).

### 5.2 Audit (D6, D16)
`SECURITY DEFINER` triggers write `audit_events`; the application roles cannot insert there or execute the trigger functions. Status changes are audited per row. Every insert into the 19 registry/provenance tables is audited **per statement** (row count + id range), so a 10⁶-row load is one audit row. Every audit row names the login user and the effective `SET ROLE` role.

### 5.3 Least privilege (D13, D17)
| Role | Can | Cannot |
|---|---|---|
| `omnievidence_app` (writers) | SELECT/INSERT; UPDATE of lifecycle columns only | DELETE; rewrite provenance; write audit |
| `omnievidence_reader` | SELECT | any write |
| `omnievidence_console` (login) | become reader or app | anything by itself (NOINHERIT) |
| `omnievidence_api` (login) | SELECT via reader; read-only by default | SET ROLE; any write, even after lifting read-only |

Two vulnerabilities were found **by testing** and fixed:
1. Table-wide UPDATE let the app role rewrite a running job's `config_hash` or `feature_set_id`. A related latent bug: `spatialrx` used `ON CONFLICT … DO UPDATE SET code_revision`, which would have re-attributed past runs to new code. Fixed with column-level grants and append-only pipeline versions (`1.0.0+<rev>`).
2. The live console logged in as superuser and relied on `SET ROLE`. Typed SQL escaped it (`DO $$ BEGIN RESET ROLE; CREATE TABLE … END $$` succeeded). Fixed with a powerless login role (migration 0005). The escape is now a regression test and part of the recovery drill.

## 6. Query workload and performance
- **SQL catalogue** (`docs/sql-catalogue.md`): 19 named, parameterized queries (Q1–Q18 and Q1b). They include 9-hop lineage (Q3), reverse impact analysis (Q4), `GROUPING SETS` cohorts (Q5), patient-level aggregation without pseudo-replication (Q6), window ranking with direction from metric definitions (Q7), `FULL JOIN` version diffs (Q9), `date_bin` + ordered-set aggregates (Q10), `LAG` audit history (Q11) and a natural-key reproducibility manifest with SHA-256 (Q18). Each has expected-result tests.
- **Index benchmarks** (`benchmarks/reports/`): every index was adopted only through a pre-registered rule (median faster *and* IQRs disjoint), with result checksums, plans and median/IQR stored in the `benchmark_*` tables. At profile M (10⁶ metrics):
  - B1: child-side FK indexes cut reverse lineage from 829 to 301 ms.
  - B2 (negative control): no change, as predicted.
  - B3: a partial index matched a full B-tree at 1% of its size.
  - B4: BRIN was 5.8× faster only when rows were physically time-ordered and 1.5× when shuffled; the B-tree won both layouts, so BRIN was rejected.
- **L profile and PG-cold:** see §6.1.

### 6.1 L profile and PG-cold (`benchmarks/reports/2026-10-27-L-and-cold.md`)
- **A harness defect came first.** The first L attempt gave impossible numbers (L baselines faster than M), because benchmark databases were migrated to head, which since 0003 contains the adopted indexes. The 9 contaminated runs are kept, marked void. The harness now refuses to measure a baseline that has non-unique indexes.
- **Profile L, warm** (10⁷ metrics), same day as M:
  - B1 1,470 → 229 ms: the gap grows from 3.8× at M to 6.4× at L, as predicted.
  - B3: the partial index takes 3.6 ms at 40 KiB, against 2.1 ms for a 38.8 MiB full B-tree.
  - B4 shuffled: B-tree 27 ms, BRIN 1,211 ms, baseline 1,762 ms.
  - **No adopted decision changes.**
- **PG-cold at M:** restarting before each sweep adds about 90 ms; B1's indexes still halve the cold time (775 → 363 ms); B3's ~10 ms saving disappears in the restart cost. No decision changes.
- **Reported against ourselves:** the B2 control passed the "faster" rule at L although its plans and buffer counts are identical. This is a false positive of the rule, likely from fixed variant order and concurrent autovacuum. Day-to-day drift moved absolute medians by up to 30% for the same data, so absolute times are compared only within a day.

## 7. Operations
- **Backup/restore (D14):** `pg_dump -Fc` plus a roles file; restore only into a new database in one transaction; per-table row count + md5 fingerprints. The first drill onto a fresh cluster **failed** (roles are cluster-wide and not in `pg_dump`). That led to the roles file; `db/restore_drill.sh` now passes, with 28/28 tables identical and both role checks refused.
- **Reproducibility:** Q18 manifests use natural keys only and are byte-identical after dump/restore.
- **CI:** GitHub Actions builds PostgreSQL 18 (C collation, as locally), applies all migrations and runs the full suite on every push.
- **Interfaces:** a read-only REST API (16 endpoints, OpenAPI docs), a localhost SQL console with live table counts and audit feed, and a static Astro site generated from the named queries.

## 8. SpatialRx results (exploratory)
- **Task A:** predict a T-cell/cytotoxic program (mean log-expression of 9 genes) for each spot from the other genes, with or without the mean of its 6 hexagonal neighbours. Leave-one-patient-out (8 folds); gene selection, PCA and scaling fitted on training patients only.
  - Mean held-out Pearson r: **0.536** (95% patient-bootstrap CI 0.424–0.660) expression-only vs **0.547** (0.440–0.666) with spatial neighbours. Spatial context helped in 6 of 8 patients (median +0.012); the CIs overlap almost completely, so this is **no evidence of a gain**.
  - Held-out R² was negative for both (−0.235, −0.219): the models rank spots within a patient but miss each patient's level.
- **Task C (negative control):** patient-level responder classification gave LOPO ROC AUC 0.250, permutation p = 0.511. Uninformative, as expected: with 4 vs 4 patients the smallest attainable permutation p-value is 1/70.

## 9. Limitations
- **Science:** 8 patients; label criterion unknown; possible slide batch and selection effects; spot-level metrics are not independent observations (uncertainty is bootstrapped over patients for this reason).
- **Benchmarks:** one Windows laptop and the dev cluster (not a dedicated host); OS file cache cannot be dropped, so "PG-cold" is PG-cold/OS-warm; index write overhead could not be resolved at 5 repetitions; B5 stops at 16 direct connections.
- **Security:** trust authentication on localhost; the NOLOGIN/LOGIN roles have no passwords. A deployment needs passwords, TLS and network rules. Batch writers still log in as `postgres` and `SET ROLE` (safe only because they run no user SQL).
- **Audit:** batch inserts are recorded as counts and id ranges, not values.

## 10. Reproduce
See `README.md`, "Development setup". In short: `db/cluster.sh init`, `uv run alembic upgrade head`, `uv run pytest`, then `uv run python -m omnievidence.ingest …`, `uv run python -m omnievidence.spatialrx`, `uv run python benchmarks/run.py S M L`, `uv run python benchmarks/b5_concurrency.py` and `db/restore_drill.sh`.
