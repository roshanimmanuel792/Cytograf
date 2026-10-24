# Index benchmarks B1–B4: results (2026-10-24)

All data is **SYNTHETIC** (`benchmarks/scenarios/generate.sql`, seed 42). Raw per-repetition timings, plans and result checksums are in the registry tables `benchmark_runs`, `benchmark_plans` and `benchmark_measurements`, and in `benchmarks/results/run-20261024T173501Z.json` (S) and `run-20261024T174016Z.json` (M). Reproduce with `uv run python benchmarks/run.py S M`.

## Environment
- PostgreSQL 18.4 (x86_64-windows, msvc), project-local cluster `db/cluster.sh` with default settings: `shared_buffers` 128 MB, `work_mem` 4 MB, `jit` on, 2 parallel workers per gather, `random_page_cost` 4, `TimeZone` UTC.
- Windows 11 (10.0.26200), AMD64 Family 25 Model 68, 16 logical CPUs, 15 GB RAM. Python 3.14.0 and psycopg 3.3.6. Schema at git `28ced45` (migrations 0001–0002).
- **Protocol:** warm (PG and OS caches warm), 3 discarded warm-up sweeps, then 20 timed sweeps. One sweep runs every parameter in a fixed, seeded list once (10 parameters for B1, B2 and B4; 1 for B3), timed client-side around execute plus fetch-all.
- **Correctness:** the md5 of every variant's ordered results matched the baseline in all 26 variant runs.
- **Decision rule (fixed in advance):** a variant is "faster" only if its median beats the baseline *and* the IQRs are disjoint, at profile M.

## Results, profile M (10⁴ processing runs, 10⁵ evaluation runs, 10⁶ metrics, 10⁵ import jobs)
| Scenario | Variant | Median ms | IQR ms | Index size | Build ms | Verdict | Plan (key nodes) |
|---|---|---:|---|---:|---:|---|---|
| B1 W13 impact | baseline | 828.8 | 735.0–878.0 | – | – | – | Seq Scan evaluation_runs / processing_runs |
| | I1a+I1b+I1c | **301.1** | 291.1–312.1 | 2.5 MiB | 319 | **faster** | Index Scans on the new FK indexes |
| B2 W3 lineage (control) | baseline | 5.2 | 4.9–8.6 | – | – | – | PK index scans only |
| | I1a+I1b+I1c | 5.9 | 5.4–6.4 | 2.5 MiB | 1583 | neutral | unchanged |
| B3 W6 stale jobs | baseline | 23.6 | 21.5–25.5 | – | – | – | Seq Scan import_jobs |
| | B-tree (status, started_at) | 3.3 | 2.9–3.9 | 3.9 MiB | 366 | faster | Index Scan i_full |
| | partial I2 | **2.7** | 2.3–3.1 | **40 KiB** | 107 | **faster** | Index Scan i2 |
| B4 W8 time window, ordered | baseline | 289.6 | 279.1–310.8 | – | – | – | Seq Scans |
| | B-tree started_at | **20.3** | 19.9–21.4 | 2.4 MiB | 316 | **faster** | Index Scans |
| | BRIN I3 | 50.0 | 48.9–53.4 | 48 KiB | 97 | faster | Bitmap Heap Scan via BRIN |
| B4 W8 time window, shuffled | baseline | 290.7 | 278.5–300.6 | – | – | – | Seq Scans |
| | B-tree started_at | **35.3** | 32.5–38.2 | 2.3 MiB | 256 | **faster** | Bitmap Heap Scan via B-tree |
| | BRIN I3 | 195.9 | 190.3–204.0 | 48 KiB | 94 | faster (barely useful) | planner chose Seq Scan for the plan sample |

Profile S (10³ evaluation runs) is in the JSON file. At that size every difference is under 5 ms and most verdicts are "neutral". One exception is B2, where the extra indexes were *slower* (3.0 vs 4.4 ms, IQRs disjoint): a small negative result, kept on record.

## Interpretation
- **B1:** confirmed. Reverse lineage walks *down* FKs, and PostgreSQL does not index the referencing side automatically. Without I1a/I1c, each impact query scans 10⁵ evaluation runs. The indexes cut the median by 64%. Adopted in migration 0003.
- **B2:** the negative control behaved as predicted. Forward lineage is all PK lookups, so the indexes changed nothing (M: IQRs overlap).
- **B3:** both indexes are about 8× faster than a sequential scan. The partial index is as fast as the full B-tree at **1% of its size**, because it only holds the ~1% of jobs that are not finished. Adopted (I2).
- **B4:** BRIN works only when row order follows time. On the ordered layout it was 5.8× faster than baseline; on the shuffled layout only 1.5×. The B-tree was fastest in both layouts. Run rows are inserted when a run is *requested* but filtered by `started_at`, so physical order is not guaranteed. Therefore **B-tree adopted, BRIN (I3) rejected.** BRIN's real advantage is size: 48 KiB vs 2.4 MiB.

## Write cost
Each index variant was also timed on a rolled-back bulk insert of 10⁴ rows (5 repetitions; `write_ms` in the JSON). These timings were dominated by FK checks and the per-row audit trigger, and varied by up to ±25% *between two baselines*. **Write overhead could not be resolved at this repetition count**, so none is claimed. Index sizes and build times above are exact.

## Limitations and deviations from the protocol
- Warm runs only. The PG-cold runs (restarting the cluster between repetitions) and profile L (10⁷ metrics) were not run.
- `track_io_timing` was off (the protocol says on). Buffer counts come from the single `EXPLAIN (ANALYZE, BUFFERS)` per variant, stored in `benchmark_plans`.
- The test suite ran once while profile M's *shuffled* database was being generated. The timed runs probably did not overlap it, but this was not verified.
- B5 (concurrent registration) is covered as a correctness test (`tests/db/test_concurrency.py`), not as a timed benchmark. B6 is covered by the rollback tests. B7 (materialized view) was not run: no latency target is failed.
