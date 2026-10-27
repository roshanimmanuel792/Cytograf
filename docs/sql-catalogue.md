# Advanced SQL Catalogue

For each query, include its question, SQL file, expected fixture result, correctness test, relevant indexes, and measured plan when applicable.

Status (2026-10-27): **Q1–Q13 and Q18 implemented** in `db/queries/`, with expected-result tests in `tests/db/test_queries.py` (Q1, Q1b, Q2, Q5, Q6, Q9, Q11) and `tests/db/test_provenance.py` (Q3, Q4, Q7, Q8, Q10, Q12, Q13, Q18). Q14–Q17 serve the site. Measured plans for Q1, Q3, Q4, Q8 and Q10 are in `benchmark_plans` (B1–B5).
- **SQL source:** each query below is a `PREPARE`d (parameterized) statement in `docs/design-validation/03_queries.sql`. It moves to `db/queries/<id>.sql` in Slice A/B.
- **Expected results:** taken from the actual output of that file against the validation fixture (`docs/design-validation/run_output.txt`). The fixture combines real GSE301720 metadata (registry, 8 subjects, labels, spot counts, 25 real file checksums) with **SYNTHETIC** provenance rows. Their metric values (0.5 / 0.6 / 0.7) are placeholders, not results.
- **Plan references:** none yet. Plans are only meaningful at benchmark scale (`docs/benchmark-protocol.md`).
- **HTTP API (D17):** 15 queries are served read-only by `src/omnievidence/api.py`, one endpoint each: Q1b, Q2, Q3, Q4, Q6, Q7, Q8, Q9, Q11, Q13, Q14, Q15, Q16, Q17, Q18. Not exposed: Q1 (a write), Q5, Q10 and Q12 (used by tests and the site only).
- **Session settings:** queries assume `SET TIME ZONE 'UTC'`. Time-dependent queries take `as_of` / bucket origin as **parameters**, never `now()`, so tests stay deterministic.

## 1. End-to-end experiment lineage (Q3, W3)
- Question: from which exact inputs, configuration and code did this metric come?
- Tables/join keys: `metrics → evaluation_runs → model_configs, splits, feature_sets → artifacts → processing_runs → pipeline_versions, dataset_versions → datasets`. There are 9 inner joins, all PK lookups, walking *up* the chain.
- SQL file: `03_queries.sql` `metric_lineage(metric_id)`.
- Expected result: exactly 1 row for metric 1. It reads: roc_auc 0.5, n_subjects 8 → run 1 (`abc1234`) → logistic_regression → leave_one_subject_out (8 folds) → expression v1 → `artifacts/synthetic.h5ad` → processing run 1 → synthetic-qc 0.0.1 → `v1-small-files` (checksum `9763a9f69010…`) → GSE301720.
- Integrity assumptions: every hop is a NOT NULL FK, so an inner join can't silently drop a row; 0 rows means the metric doesn't exist. RESTRICT FKs prevent an upstream row from disappearing.
- Plan reference: B2 (negative control: PK-only plan expected at every scale).

## 1b. Reverse lineage / impact analysis (Q4, W13)
- Question: if a dataset version is found to be faulty, what was derived from it?
- Technique: 5-table join walking *down* the chain, with LEFT JOIN to metrics and `count(DISTINCT …)` per experiment.
- Expected result: `synthetic-loso-demo | artifacts 1 | feature_sets 2 | evaluation_runs 2 | metrics 4`. The unused artifact is correctly excluded by the inner join to feature_sets.
- Indexes: needs the child-side FK indexes I1a/I1c, which are absent in the baseline. This is the main index experiment (B1).

## 2. CTE cohort and quality summary (Q5, W4)
- Question: how many subjects, samples, sections and spots per label value and tissue site, and how much is unknown?
- Grouping level: CTEs (`lab` → `per_sample`), then `GROUPING SETS ((label, site), (label), ())`. `grouping()` tells subtotal rows apart from rows whose label is genuinely NULL, which are shown as `(missing)`.
- SQL file: `03_queries.sql` `cohort_summary(dataset_version_id, label_name)`.
- Expected result (GSE301720 metadata — real):

  | label | site | subjects | spots | slide unknown |
  |---|---|---:|---:|---:|
  | Non-Responder | Oral Cavity | 1 | 2,608 | 1 |
  | Non-Responder | Oropharynx | 3 | 8,065 | 3 |
  | Non-Responder | (all) | 4 | 10,673 | 4 |
  | Responder | Nasal Cavity | 1 | 2,945 | 1 |
  | Responder | Oropharynx | 3 | 5,429 | 3 |
  | Responder | (all) | 4 | 8,374 | 4 |
  | (all) | (all) | 8 | 19,047 | 8 |

  These totals match `docs/dataset-audit.md`.
- Missing-label/sample-count guardrails: LEFT JOINs keep unlabelled subjects as `(missing)` (missing ≠ zero). `n_slide_unknown` surfaces the batch gap. Counts are subjects, never spots, as the unit of evidence.

## 2b. Patient-level cohort comparison (Q6, W15)
- Question: compare groups without pseudo-replication.
- Technique: aggregate **per subject first** (CTE), then per group with `percentile_cont(0.5) WITHIN GROUP`. Comparing spot rows directly would weight patients by spot count.
- Expected result (real metadata): Non-Responder n=4, median spots/subject 2,607 (2,511–2,948). Responder n=4, median 1,951.5 (1,526–2,945). This is descriptive only; no inference is drawn.

## 3. Window-function experiment ranking (Q7, W5)
- Comparable task/cohort filters: same `experiment_id` and `split_id` (hence the same dataset version and subjects), the same metric, `partition = 'test'`, `fold IS NULL` (aggregate), and `status = 'succeeded'`. Runs from different splits are never ranked together.
- Metric direction and tie handling: direction comes from `metric_definitions.higher_is_better` via `ORDER BY CASE WHEN higher_is_better THEN -value ELSE value END`. `rank()` gives ties the same rank. Each row also shows `count(*) OVER (PARTITION …)` (runs in task) and `value - first_value(value) OVER w` (gap to best).
- SQL file: `03_queries.sql` `rank_runs(metric_name)`.
- Expected result (SYNTHETIC values):
  - `roc_auc`: both runs tie at 0.5, rank 1/1, 2 runs in task.
  - `log_loss` (lower is better): run 2 (0.6) is rank 1, run 1 (0.7) is rank 2, with a gap of 0.1 (floating-point `0.09999…`). The ranking test must compare with a tolerance.

## 4. Failed/stale imports and orphaned artifacts (Q8, W6)
- Staleness definition: `status = 'running' AND started_at < $as_of - $interval`. "Failed" means failed with no later success under the same idempotency key. Two artifact checks: the producing run is not `succeeded`, or the artifact has no feature set (`NOT EXISTS` anti-join).
- SQL file: `03_queries.sql` `health_check(as_of, interval)`.
- Expected result (as_of `2026-10-21 12:00Z`, 6 h): `artifact_without_feature_set` #2; `failed_import_job` #3; `stale_import_job` #2. The healthy job 1 and artifact 1 are excluded.
- Index: I2 (partial) is the candidate; benchmark B3.

## 5. Dataset-version/checksum comparison (Q9, Q1, Q1b; W7, W1)
- Duplicate/version policy:
  - A version is identified by `(dataset_id, content_checksum)`.
  - Re-registering identical content returns the existing version (Q1: `INSERT … ON CONFLICT DO NOTHING RETURNING` plus a fallback `SELECT`). The expected result is `(1, created = false)`, with the version count unchanged at 2.
  - Q1b recomputes the manifest checksum in SQL: `sha256` over `string_agg(path TAB sha LF ORDER BY path COLLATE "C")`. Expected: `manifest_matches = t`, 25 files, 738,556 bytes. This matches the checksum computed independently in Python.
- Diff: Q9 `version_diff(a, b)` uses a `FULL JOIN` on `relative_path` with `IS DISTINCT FROM` on `sha256`. Expected: README.txt `added`; CK17-5 barcodes `changed`; the 3 CK17-208 files `removed`.
- **Concurrency caveat (to test in Slice A):** under READ COMMITTED, if a concurrent transaction inserts the same checksum, `ON CONFLICT DO NOTHING` waits for it and then skips the insert. The fallback `SELECT` in the *same statement* still uses the statement's earlier snapshot and can return **zero rows**. The caller must re-run the `SELECT` as a new statement. Observed in `tests/db/test_concurrency.py` (two runs): 1 of 2 sessions, and 5 then 7 of 8 sessions, needed the fallback. With it, every session got the single version id and no errors were raised. This is a correctness observation, not a timing; B5 measures the rate under load.

## 6. Operational time-series aggregation (Q10, W8)
- Time bucket and timezone: `date_bin($bucket, started_at, $origin)` with an explicit origin, in UTC. Validation printed buckets in the session's `+05:30` zone, confirming that sessions must fix `TimeZone`.
- Technique: `UNION ALL` of processing and evaluation runs; `count(*)`; and `percentile_cont(0.5) WITHIN GROUP (…) FILTER (WHERE finished_at IS NOT NULL)`, an ordered-set aggregate with a FILTER (verified to work on PG 18.4).
- SQL file: `03_queries.sql` `ops_series(from, to, bucket)`.
- Expected result (SYNTHETIC times; printed as `16:30+05:30` and `15:30+05:30`): evaluation 11:00Z bucket, succeeded n=2, median 90 s; processing 10:00Z bucket, succeeded n=1, median 1,800 s.
- Index: I3 (BRIN vs B-tree), benchmark B4.

## 7. Audit queries (Q11, Q12, W14)
- Q11 `audit_history(table, id)`: state history with `lag(event_time) OVER (ORDER BY audit_event_id)` for time since the previous event. Expected for import job 3: `status:pending → status:running (from pending) → status:failed (from running)`.
- Q12: audit events per table × action. Expected status rows: import_jobs pending 3 / running 3 / succeeded 1 / failed 1; processing_runs 1/1/1; evaluation_runs 2/2/2. Since 0006 there is also one `insert` row per INSERT statement into each audited table (the test asserts their presence, not their counts, because other tests commit rows to the shared test DB). All rows were written by triggers, not by the app.

## 8. Split leakage check (Q13)
- Per-fold train/test counts and fold coverage. Expected: each fold has 1 test + 7 train subjects; `folds_present = n_folds = 8`; `subjects_tested = 8`. This is the test-time check for the two invariants that constraints don't cover (`fold < n_folds`, each subject tested exactly once).

## Optional materialized view
- Why ordinary query/view is insufficient: **not established.** No latency has been measured for any query yet, and W12 (dashboard summary) has no stated latency target. Until both exist, there is no case for a materialized view.
- Refresh policy/staleness tolerance: only if adopted. It would be `REFRESH MATERIALIZED VIEW CONCURRENTLY` (needs a unique index), with the staleness tolerance stated in the dashboard.
- Correctness comparison: the MV result must equal the base query (EXCEPT both ways = empty).
- Measured benefit and refresh cost: B7, optional, run only if W12 fails a stated latency target at the L profile.

## 9. Dashboard queries (Q14–Q16)
- **Q14 `q14_registry_overview` (W12):** headline counts as scalar subqueries. A plain query: no materialized view, because no latency target has been failed (B7 not triggered).
- **Q15 `q15_benchmark_summary` (W9):** the latest run per (scenario, profile/layout) via `DISTINCT ON`, with the per-variant summary unpacked through `CROSS JOIN LATERAL jsonb_each`, and a correlated count of the raw repetitions in `benchmark_measurements`.
- **Q16 `q16_experiment_metrics` (W5):** every metric of one experiment with its feature family and model. A `LEFT JOIN` to `split_assignments` on `(split, fold, partition = 'test')` maps each per-fold metric to its held-out patient; aggregate rows (`fold IS NULL`) have no patient.
- **Q15** also returns `recovered` and `registrations`, which only B5 fills (concurrency recovery counts).

## 10. Reproducibility manifest (Q18, W3)
- Question: what exactly must be fixed to re-run this evaluation, as one document whose hash identifies the recipe?
- SQL file: `db/queries/q18_reproducibility_manifest.sql`. It is the forward lineage of Q3 plus the split's fold membership, assembled with `jsonb_build_object`, nested `jsonb_object_agg` (fold → partition → sorted subject keys) and `sha256(convert_to(manifest::text, 'UTF8'))`.
- **Natural keys only** (accession, version label, checksums, subject keys, config hashes), never surrogate ids. Outputs (metrics) and timestamps are excluded. So two runs with the same recipe get the same `manifest_sha256`, and the hash is identical in any database with the same provenance.
- Expected result (fixture): run 1 → GSE301720, expression feature set, 8 folds, each subject in `test` exactly once and never in `train` and `test` in the same fold. The hash is stable on re-query and differs for run 2 (other feature set); an unknown id returns 0 rows. Tests: `test_q18_reproducibility_manifest`, and `test_manifests_identical_after_restore` (same hashes after dump/restore).
