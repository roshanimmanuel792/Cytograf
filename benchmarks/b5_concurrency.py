"""B5 (docs/benchmark-protocol.md): concurrency of idempotent dataset-version registration. All data is SYNTHETIC.

Per session count N: a fresh database from migrations; N sessions run ROUNDS registrations in lock-step (a barrier
before each round), all N registering the same new checksum in that round, so every round is a real collision.
  baseline (naive) : SELECT; if absent INSERT. A lost race raises unique_violation; the session rolls back and re-SELECTs.
  on_conflict      : Q1 (INSERT ... ON CONFLICT DO NOTHING + SELECT); a zero-row snapshot result re-runs the SELECT.
Correctness: exactly one dataset_versions row per checksum, and in every round all N sessions report the same id and
exactly one reports created. Timing: per round, first session start to last session finish (client wall clock);
the first WARMUP rounds are discarded.

Usage: uv run python benchmarks/b5_concurrency.py [ROUNDS]
"""
import hashlib
import json
import statistics
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

sys.path.insert(0, str(Path(__file__).parent))
from run import SEED, decide, environment  # noqa: E402

from omnievidence.db import DATABASE_URL, ROOT, fresh_database, migrate, query  # noqa: E402

SESSIONS, WARMUP = (2, 4, 8, 16), 20
SELECT = ("SELECT dataset_version_id FROM dataset_versions "
          "WHERE dataset_id = %(dataset_id)s AND content_checksum = %(content_checksum)s")
INSERT = ("INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) "
          "VALUES (%(dataset_id)s, %(version_label)s, %(content_checksum)s) RETURNING dataset_version_id")


def naive(c, p):
    """Returns (id, created, recovered): recovered = this call needed a second statement to find the winner."""
    try:
        with c.transaction():
            row = c.execute(SELECT, p).fetchone()
            return (row[0], False, False) if row else (c.execute(INSERT, p).fetchone()[0], True, False)
    except psycopg.errors.UniqueViolation:  # lost the race: another session committed between our SELECT and INSERT
        return c.execute(SELECT, p).fetchone()[0], False, True


def on_conflict(c, p):
    with c.transaction():
        row = c.execute(query("q01_register_version"), p).fetchone()
    if row is None:  # the statement's snapshot predates the winner's commit
        return c.execute(SELECT, p).fetchone()[0], False, True
    return row[0], row[1], False


def run(url, dataset_id, n, variant, fn, rounds):
    barrier = threading.Barrier(n)
    spans = [[None] * n for _ in range(rounds)]  # (start, end, id, created, recovered) per round per session
    errors = []

    def worker(s):
        try:
            with psycopg.connect(url, autocommit=True) as c:
                for i in range(rounds):
                    p = {"dataset_id": dataset_id, "version_label": f"{variant}-{i}-s{s}",
                         "content_checksum": hashlib.sha256(f"{SEED}/{n}/{variant}/{i}".encode()).hexdigest()}
                    barrier.wait()
                    t0 = time.perf_counter()
                    vid, created, recovered = fn(c, p)
                    spans[i][s] = (t0, time.perf_counter(), vid, created, recovered)
        except Exception as e:  # any unhandled error fails the variant's correctness check
            errors.append(repr(e))
            barrier.abort()

    threads = [threading.Thread(target=worker, args=(s,)) for s in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    timed = [r for r in spans[WARMUP:] if None not in r]
    round_ok = [len({x[2] for x in r}) == 1 and sum(x[3] for x in r) == 1 for r in timed]
    ms = [(max(x[1] for x in r) - min(x[0] for x in r)) * 1000 for r in timed]
    with psycopg.connect(url) as c:
        counts = [cnt for (cnt,) in c.execute(
            "SELECT count(*) FROM dataset_versions WHERE version_label LIKE %s GROUP BY content_checksum "
            "ORDER BY content_checksum", [f"{variant}-%"]).fetchall()]
        p = {"dataset_id": dataset_id, "version_label": "plan", "content_checksum": "f" * 64}
        with c.transaction(force_rollback=True):
            plan = c.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "
                             + (query("q01_register_version") if fn is on_conflict else INSERT), p).fetchone()[0]
    q = statistics.quantiles(ms, n=4)
    correct = not errors and all(round_ok) and len(counts) == rounds and set(counts) == {1}
    return dict(errors=errors, elapsed_ms=ms, round_ok=round_ok, median_ms=statistics.median(ms), q1_ms=q[0],
                q3_ms=q[2], min_ms=min(ms), max_ms=max(ms), recovered=sum(x[4] for r in timed for x in r),
                registrations=len(timed) * n, versions=len(counts), duplicates=sum(cnt != 1 for cnt in counts),
                plan=plan, correct=correct,
                # end-state shape (one row per checksum, rounds checksums): equal for both variants iff both are correct
                result_checksum=hashlib.md5(repr((len(counts), sorted(set(counts)))).encode()).hexdigest())


def record(registry, n, rounds, env, variants):
    scen = registry.execute(
        "INSERT INTO benchmark_scenarios (name, version, workload_id, question) VALUES ('B5', 1, 'W1/W10', %s) "
        "ON CONFLICT (name, version) DO UPDATE SET question = EXCLUDED.question RETURNING benchmark_scenario_id",
        ["Naive SELECT-then-INSERT vs INSERT ... ON CONFLICT for concurrent idempotent registration"]).fetchone()[0]
    run_id = registry.execute(
        "INSERT INTO benchmark_runs (benchmark_scenario_id, scale_profile, is_synthetic, generator_seed, schema_revision, "
        "pg_version, environment, cache_protocol, warmup_count, repetitions) "
        "VALUES (%s, %s, true, %s, %s, %s, %s, %s, %s, %s) RETURNING benchmark_run_id",
        [scen, f"sessions={n}", SEED, env["git"], env["pg_version"],
         Jsonb({**env, "variants": {k: {x: v[x] for x in ("decision", "median_ms", "q1_ms", "q3_ms", "recovered",
                                                          "registrations", "duplicates", "errors")}
                                    for k, v in variants.items()}}),
         "warm; lock-step rounds; one repetition = one colliding round across all sessions",
         WARMUP, len(variants["baseline"]["elapsed_ms"])]).fetchone()[0]
    for name, v in variants.items():
        registry.execute("INSERT INTO benchmark_plans VALUES (%s, %s, NULL, %s, %s)",
                         [run_id, name, Jsonb(v["plan"]), v["result_checksum"]])
        with registry.cursor() as cur:
            cur.executemany("INSERT INTO benchmark_measurements (benchmark_run_id, variant, repetition, elapsed_ms, "
                            "rows_returned, correctness_passed) VALUES (%s, %s, %s, %s, 1, %s)",
                            [(run_id, name, i + 1, ms, ok) for i, (ms, ok) in enumerate(zip(v["elapsed_ms"], v["round_ok"]))])
    return run_id


def main(rounds):
    results = []
    for n in SESSIONS:
        url = fresh_database(f"omnievidence_bench_b5_{n}")
        migrate(url)
        with psycopg.connect(url, autocommit=True) as c:
            c.execute("INSERT INTO data_sources (name, base_url) VALUES ('SYNTHETIC B5', 'https://example.org')")
            dataset_id = c.execute("INSERT INTO datasets (source_id, accession, title) SELECT source_id, 'SYNTH-B5', "
                                   "'SYNTHETIC B5' FROM data_sources RETURNING dataset_id").fetchone()[0]
            env = environment(c)
        variants = {}
        for name, fn in (("baseline", naive), ("on_conflict", on_conflict)):  # decide() compares against "baseline"
            v = variants[name] = run(url, dataset_id, n, name, fn, rounds)
            print(f"N={n:2d} {name:12s} median {v['median_ms']:6.2f} ms IQR [{v['q1_ms']:.2f}, {v['q3_ms']:.2f}] "
                  f"recovered {v['recovered']}/{v['registrations']} dup {v['duplicates']} errors {len(v['errors'])} "
                  f"correct={v['correct']}", flush=True)
        decide(variants)
        with psycopg.connect(DATABASE_URL, autocommit=True) as registry:
            run_id = record(registry, n, rounds, env, variants)
        results.append(dict(run_id=run_id, scenario="B5", sessions=n, rounds=rounds, warmup=WARMUP, env=env,
                            variants={k: {x: y for x, y in v.items() if x not in ("plan", "round_ok")}
                                      for k, v in variants.items()}))
    out = ROOT / "benchmarks" / "results" / f"b5-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.json"
    out.write_text(json.dumps(results, indent=1, default=str))
    print(f"wrote {out}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1020)
