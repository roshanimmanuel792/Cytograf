# B5 concurrent idempotent registration: results (2026-10-27)

All data is **SYNTHETIC** (seeded checksums in an otherwise empty, freshly migrated database). Raw results: `benchmarks/results/b5-20261027T130712Z.json`; registry rows: `benchmark_runs` 14–17 (8,000 rows in `benchmark_measurements`, one EXPLAIN (ANALYZE, BUFFERS) plan per variant in `benchmark_plans`). Command: `uv run python benchmarks/b5_concurrency.py` (default 1,020 rounds).

## Question
W1/W10: when N sessions register the same dataset content at the same moment, does `INSERT … ON CONFLICT DO NOTHING` (Q1) behave better than the naive "SELECT, then INSERT if absent"?

## Environment
PostgreSQL 18.4 (project-local cluster, port 55433, default settings: `shared_buffers` 128 MB, `jit` on, `track_io_timing` off); Windows 11, 16 logical cores, 15 GB RAM; Python 3.12, psycopg 3, one connection per session, autocommit (one transaction per registration). Git `6b84b7e` with the uncommitted B5 script in the working tree.

## Protocol
- N ∈ {2, 4, 8, 16} sessions (threads, each with its own connection). Each of 1,020 rounds starts at a barrier, and all N sessions then register **the same new checksum**, so every round is a real collision. The first 20 rounds are warm-up and are discarded; 1,000 rounds are timed.
- **baseline (naive):** in one transaction, `SELECT`; if absent, `INSERT`. A session that loses the race gets `unique_violation`; it rolls back and re-`SELECT`s (a correct client must do this).
- **on_conflict:** Q1 (`INSERT … ON CONFLICT DO NOTHING RETURNING` + `SELECT` in one statement). If the statement returns 0 rows (its snapshot predates the winner's commit), the session re-runs the `SELECT` as a new statement.
- **Timing:** one repetition = one round, measured from the first session's start to the last session's finish (client wall clock).
- **Correctness (both variants):** in every round all N sessions report the same `dataset_version_id` and exactly one reports `created`; the end state has exactly one row per checksum and 1,000 checksums; no unhandled exception.
- **Decision rule (fixed in advance, as for B1–B4):** "faster" only if the median beats the baseline and the IQRs are disjoint.

## Results
| Sessions | Variant | Median ms | IQR ms | Min | Max | Second statement needed | Duplicate rows | Unhandled errors | Verdict |
|---:|---|---:|---|---:|---:|---|---:|---:|---|
| 2 | baseline | 1.90 | 1.79–2.05 | 1.50 | 5.27 | 1,000 / 2,000 (unique_violation) | 0 | 0 | baseline |
| 2 | on_conflict | 1.76 | 1.62–1.89 | 1.35 | 121.09 | 1,000 / 2,000 (0-row snapshot) | 0 | 0 | neutral |
| 4 | baseline | 3.20 | 3.00–3.46 | 2.52 | 34.91 | 2,993 / 4,000 | 0 | 0 | baseline |
| 4 | on_conflict | 3.18 | 2.98–3.41 | 2.42 | 5.01 | 2,841 / 4,000 | 0 | 0 | neutral |
| 8 | baseline | 7.47 | 6.79–7.98 | 4.87 | 69.91 | 6,918 / 8,000 | 0 | 0 | baseline |
| 8 | on_conflict | 5.18 | 4.92–5.51 | 4.09 | 33.08 | 5,682 / 8,000 | 0 | 0 | **faster** (IQRs disjoint) |
| 16 | baseline | 11.27 | 10.95–11.73 | 8.96 | 60.93 | 14,530 / 16,000 | 0 | 0 | baseline |
| 16 | on_conflict | 11.00 | 10.32–11.96 | 8.55 | 26.74 | 9,722 / 16,000 | 0 | 0 | neutral |

## Interpretation
- **Correctness came from the UNIQUE constraint, not from the client code.** Both variants ended every run with exactly one version per checksum. The naive variant is only correct because `UNIQUE (dataset_id, content_checksum)` rejected the losers; without the constraint it would have created duplicates. This confirms design decision D5.
- **The real difference is errors.** The naive variant turned 14,530 of 16,000 registrations at 16 sessions into server-side `unique_violation` errors. That means an aborted transaction, an ERROR line in the server log, and a client that must know to retry. With ON CONFLICT there were none.
- **Q1 does not save the second round trip under contention.** Under READ COMMITTED, a loser's `ON CONFLICT DO NOTHING` waits for the winner to commit, but the `SELECT` branch of the same statement still uses the statement's older snapshot and returns 0 rows. So 9,722 / 16,000 losers needed the fallback `SELECT` anyway. This was already documented in `q01_register_version.sql`; B5 measures how often it happens. A variant that always returns the row (`ON CONFLICT DO UPDATE SET … RETURNING`) would avoid it, but it writes a new tuple version on every duplicate and needs UPDATE privilege on `dataset_versions`, which the app role deliberately lacks. It was not run.
- **Latency:** faster only at 8 sessions (−31% median, IQRs disjoint). At 2, 4 and 16 sessions the difference is inside the spread. Latency grows roughly linearly with N for both, because all N sessions serialize on the same unique-index entry.
- **Decision:** keep Q1 (ON CONFLICT). The deciding reason is zero errors, not speed.

## Limitations and deviations from the protocol
- The protocol said that the naive variant produces errors "under contention". The run counts them and recovers from them instead of aborting, so that both variants can be compared on correctness and latency.
- Only warm runs. N is limited to 16 direct connections (no pooler). Client threads share one Python process; the GIL is released during network I/O, but the client is still part of the measured latency.
- Max values (up to 121 ms) are single outliers, consistent with Windows scheduling. They are reported, not removed.
- `track_io_timing` was off (cluster default), as in the B1–B4 runs.
