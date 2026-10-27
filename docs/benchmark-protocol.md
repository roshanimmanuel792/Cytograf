# DBMS Benchmark Protocol

## Benchmark plan (proposed, 2026-10-21; B1–B4 run 2026-10-24 at S/M; B5, PG-cold M and L run 2026-10-27; see `benchmarks/reports/`)
No timing, speedup or plan shape below is a result. Each item is a **hypothesis with a pre-stated decision rule**. Results go into the per-run report template further down, and into the `benchmark_*` tables.

### Environment and isolation
- **Dedicated benchmark cluster:** `initdb` with the installed PostgreSQL 18.4 binaries, on its own port, in a directory outside the repo. It is never the user's `postgresql-x64-18` service. This lets us restart PostgreSQL for PG-cold runs and fix settings without disturbing other work. No Docker is needed (none is installed).
- **Recorded per run:**
  - `version()`, schema revision, and the full `pg_settings` diff from defaults (`shared_buffers`, `work_mem`, `effective_cache_size`, `random_page_cost`, `jit`, `max_parallel_workers_per_gather`);
  - CPU model, core count, RAM, disk type, OS build;
  - power plan (Windows "High performance" if allowed);
  - the generator seed.
- `track_io_timing = on`. JIT stays at its default, but it is recorded, because JIT can dominate short queries.
- Results are written to the main registry DB's `benchmark_*` tables and exported to `benchmarks/results/*.csv|json`.

### Synthetic data (labelled synthetic everywhere)
- Deterministic generator in SQL: `setseed(seed)` + `generate_series`, run through the same migrations as the real schema, so constraints apply to the synthetic data too.
- Scale profiles (row counts are targets; actual counts are recorded):

  | Profile | dataset_versions | processing_runs | artifacts | feature_sets | evaluation_runs | metrics | import_jobs (non-terminal) |
  |---|---:|---:|---:|---:|---:|---:|---:|
  | S | 10 | 10² | 2·10² | 4·10² | 10³ | 10⁴ | 10³ (1%) |
  | M | 10² | 10⁴ | 2·10⁴ | 4·10⁴ | 10⁵ | 10⁶ | 10⁵ (1%) |
  | L | 10³ | 10⁵ | 2·10⁵ | 4·10⁵ | 10⁶ | 10⁷ | 10⁶ (0.1%) |

  L is run only if the M results and disk space (to be measured) allow it on the 15 GB RAM laptop. *Run 2026-10-27: about 2.5 GB per layout, 10–11 min to generate; results in `benchmarks/reports/2026-10-27-L-and-cold.md`.*
- **Baseline guard (added 2026-10-27):** benchmark databases are migrated to head and then have the 0003-adopted indexes dropped; `run.py` refuses to measure if any non-unique index remains on the benchmarked tables. Without the guard, a migration that adopts an index silently turns every later baseline into a variant.
- `VACUUM (ANALYZE)` after every load, before any measurement.

### Measurement protocol (all scenarios)
1. **Correctness first:** the md5 of the ordered result set must be identical for baseline and variant (`benchmark_plans.result_checksum`). A mismatch voids the run.
2. **Plan capture:** one `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` per variant, executed separately from the timed runs, because ANALYZE instrumentation adds overhead.
3. **Timing:** client-side wall clock (`time.perf_counter` around execute + fetch-all) over the same parameterized statement. Warm protocol: 3 discarded warm-ups, then 20 timed repetitions. PG-cold protocol: restart the benchmark cluster before each of 10 repetitions (`run.py --cold`; it restarts the dev cluster through `db/cluster.sh`). Windows' OS file cache cannot be dropped, so these runs are labelled "PG-cold / OS-warm", never "cold".
4. **Parameters:** a fixed, seeded list of parameter values, the same for every variant. This avoids rewarding a variant for one lucky key.
5. **Report:** median, IQR, min, max and n for every variant; rows returned; shared hit/read blocks; temp I/O; and the plan node types. Never only the best timing.
6. **Write/storage cost** for index variants: `pg_relation_size` of each index; build time; and a timed bulk insert of 10⁵ rows into the indexed table with and without the index (same protocol).
7. **Decision rule (fixed before running):** keep a variant only if, at profile M, its median beats the baseline and the IQRs do not overlap, *and* its storage/write cost is reported and judged acceptable in the report. Otherwise the result is recorded as neutral or negative and the variant is reverted.

### Scenarios
| ID | Question | Workload | Baseline | Variant(s) | Scales | Correctness check | Hypothesis (unverified) |
|---|---|---|---|---|---|---|---|
| B1 | Do child-side FK indexes help reverse lineage? | W13 Q4 | PK/UNIQUE only | + I1a, I1b, I1c | S, M, L | identical result checksum | seq scans on `evaluation_runs` / `processing_runs` become index scans; the gap grows with scale |
| B2 | Does forward lineage need anything beyond PKs? (negative control) | W3 Q3 | PK/UNIQUE only | + I1a–c | S, M, L | identical | **no** improvement expected: every hop is a PK lookup |
| B3 | Best index for stale-job lookup | W6 Q8 | none | full B-tree `(status, started_at)`; partial I2 | M, L | identical | partial ≈ full on latency, much smaller; both add write cost on status changes (non-HOT) |
| B4 | BRIN vs B-tree for time windows | W8 Q10 | none | B-tree `(started_at)`; BRIN I3 | M, L × {append-ordered, shuffled load} | identical | BRIN competitive only when physically correlated; useless on the shuffled load |
| B5 | Concurrency of idempotent registration | W1/W10 Q1 | naive `SELECT` then `INSERT` | `INSERT … ON CONFLICT DO NOTHING` + retry `SELECT` | 2, 4, 8, 16 sessions × 1,000 registrations of colliding checksums | exactly 1 version row per checksum; 0 orphan files | naive: unique-violation errors under contention; ON CONFLICT: none. Also counts the zero-row snapshot cases |
|  | *B5 as run (2026-10-27):* | | | | 2, 4, 8, 16 sessions × 1,000 timed lock-step colliding rounds (+20 warm-up); `benchmarks/b5_concurrency.py` | per round: one id, one creator; end state one row per checksum | Result: both always correct (the UNIQUE constraint arbitrates); naive raised up to 14,530 / 16,000 unique_violations and recovered by re-SELECT, ON CONFLICT none; faster only at 8 sessions. Deviation: naive recovers instead of aborting. [Report](../benchmarks/reports/2026-10-27-b5-concurrency.md) |
| B6 | Atomicity under injected failure | W1 | — | failure injected at a random file within the manifest transaction | 1,000 registrations | 0 partial versions (no version without its complete manifest; Q1b matches for all) | integrity only, no timing claim |
| B7 | Materialized view for dashboard (optional) | W12 | plain query | MV + `REFRESH … CONCURRENTLY` | L | MV EXCEPT query = ∅ both ways | run only if W12 misses a stated latency target |

### Integrity checks run before every benchmark
- Q1b manifest checksum matches for a sample of versions.
- Q13 split coverage.
- `SELECT count(*)` per table equals the generator's reported counts.

If any check fails, the benchmark does not run.

## Research question
What database workload/design decision is being tested?

## Scenario
- Name/version:
- Query/transaction:
- Baseline:
- Variant:
- Correctness assertion:
- Data scale and row counts:
- Synthetic or real metadata:
- Why it matters:

## Environment
- OS/hardware:
- PostgreSQL version:
- Schema/migration revision:
- Configuration:
- Generator version/seed:
- Concurrency:
- Cache/warm-up protocol:
- Repetitions:

## Measurements — record actual values only
- Raw elapsed times:
- Median and spread:
- Rows returned/affected:
- `EXPLAIN (ANALYZE, BUFFERS)`:
- Shared hit/read blocks:
- Temporary I/O:
- Index size:
- Write overhead:
- Correctness comparison:
- Errors/outliers:

## Interpretation
- Did the variant improve the target workload?
- Is the difference repeatable?
- Could cache, planner, selectivity, or scale dominate?
- What trade-offs were introduced?
- What did not improve?
- Decision: keep / revert / further test.

## Reproduction
- Commands and SQL paths:
- Fixture/generator command:
- Raw result artifact:
- Commit hash:
- Limitations:
