"""DBMS benchmark runner (docs/benchmark-protocol.md). All data is SYNTHETIC.

For each profile/layout: build a fresh database from migrations, generate data, VACUUM ANALYZE, then per scenario and
variant: create indexes (size + build time), check the result checksum against baseline, capture one
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON), run 3 warm-up and 20 timed sweeps over a fixed seeded parameter list.
Results go to the registry database's benchmark_* tables and to benchmarks/results/*.json.
--cold: PG-cold / OS-warm protocol. Restart the cluster (db/cluster.sh) before each of COLD_REPS timed sweeps, no
warm-up. Windows' OS file cache cannot be dropped, so this is never labelled "cold".

Usage: uv run python benchmarks/run.py [--cold] S M L
"""
import hashlib
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from omnievidence.db import DATABASE_URL, ROOT, fresh_database, migrate, query

REGISTRY_URL = DATABASE_URL
SEED, WARMUP, REPS, COLD_REPS = 42, 3, 20, 10
PROFILES = {  # docs/benchmark-protocol.md scale profiles
    "S": dict(n_dv=10, n_pr=100, n_eval=1_000, n_jobs=1_000, live_every=100),
    "M": dict(n_dv=100, n_pr=10_000, n_eval=100_000, n_jobs=100_000, live_every=100),
    "L": dict(n_dv=1_000, n_pr=100_000, n_eval=1_000_000, n_jobs=1_000_000, live_every=1_000),
}
UTC = timezone.utc
STALE_SQL = ("SELECT import_job_id, started_at FROM import_jobs "
             "WHERE status = 'running' AND started_at < %(as_of)s - %(stale_after)s ORDER BY import_job_id")
# Migration 0003 adopted the winners of B1/B3/B4. A baseline must not contain them, so they are dropped after migrating
# to head; baseline_is_index_free() then refuses to measure if any other non-unique index exists on these tables.
ADOPTED = ["evaluation_runs_feature_set_id_idx", "evaluation_runs_experiment_id_idx", "processing_runs_dataset_version_id_idx",
           "import_jobs_live_started_at_idx", "processing_runs_started_at_idx", "evaluation_runs_started_at_idx"]
BENCHED = ("evaluation_runs", "processing_runs", "import_jobs", "metrics", "artifacts", "feature_sets")
I1 = ["CREATE INDEX i1a ON evaluation_runs (feature_set_id)",
      "CREATE INDEX i1b ON evaluation_runs (experiment_id)",
      "CREATE INDEX i1c ON processing_runs (dataset_version_id)"]


def scenarios(p, rng):
    dvs = [{"dataset_version_id": v} for v in rng.sample(range(1, p["n_dv"] + 1), min(10, p["n_dv"]))]
    metric_ids = [{"metric_id": m} for m in rng.sample(range(1, p["n_eval"] * 10 + 1), 10)]
    end = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=p["n_jobs"])
    eval_span_s = p["n_eval"] * 6
    windows = []
    for _ in range(10):  # 1-hour windows inside the generated range
        start = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=rng.randrange(0, max(eval_span_s - 3600, 1)))
        windows.append({"from_ts": start, "to_ts": start + timedelta(hours=1), "bucket": timedelta(minutes=10)})
    return {
        "B1": dict(workload="W13", question="Do child-side FK indexes help reverse lineage (impact analysis)?",
                   sql=query("q04_version_impact"), params=dvs, variants={"baseline": [], "fk_indexes_I1": I1}),
        "B2": dict(workload="W3", question="Negative control: does forward lineage gain anything from FK indexes?",
                   sql=query("q03_metric_lineage"), params=metric_ids, variants={"baseline": [], "fk_indexes_I1": I1}),
        "B3": dict(workload="W6", question="Best index for the stale-job lookup: none, full B-tree or partial?",
                   sql=STALE_SQL, params=[{"as_of": end, "stale_after": timedelta(hours=6)}],
                   variants={"baseline": [],
                             "btree_status_started": ["CREATE INDEX i_full ON import_jobs (status, started_at)"],
                             "partial_I2": ["CREATE INDEX i2 ON import_jobs (started_at) WHERE status IN ('pending','running')"]},
                   write=("import_jobs", "INSERT INTO import_jobs (dataset_id, idempotency_key, status, dataset_version_id, "
                          "started_at, finished_at) SELECT 1, 'w' || i, 'succeeded', 1, now(), now() FROM generate_series(1, 10000) i")),
        "B4": dict(workload="W8", question="BRIN vs B-tree for time-window aggregation, by physical layout",
                   sql=query("q10_ops_series"), params=windows,
                   variants={"baseline": [],
                             "btree_started_at": ["CREATE INDEX b_pr ON processing_runs (started_at)",
                                                  "CREATE INDEX b_er ON evaluation_runs (started_at)"],
                             "brin_I3": ["CREATE INDEX r_pr ON processing_runs USING brin (started_at)",
                                         "CREATE INDEX r_er ON evaluation_runs USING brin (started_at)"]},
                   write=("evaluation_runs", "INSERT INTO evaluation_runs (experiment_id, split_id, model_config_id, feature_set_id, "
                          "dataset_version_id, code_revision, environment, status, started_at, finished_at) "
                          "SELECT experiment_id, split_id, model_config_id, feature_set_id, dataset_version_id, "
                          "'f' || lpad(to_hex(evaluation_run_id), 7, '0'), '{}', "
                          "'succeeded', started_at, finished_at FROM evaluation_runs ORDER BY evaluation_run_id LIMIT 10000")),
    }


def baseline_is_index_free(c):
    extra = c.execute("SELECT i.indexrelid::regclass::text FROM pg_index i WHERE i.indrelid::regclass::text = ANY(%s) "
                      "AND NOT i.indisunique", [list(BENCHED)]).fetchall()
    assert not extra, f"baseline contains non-unique indexes {extra}; results would not be a baseline"


def sweep(c, sql, params):
    t0 = time.perf_counter()
    rows = 0
    for p in params:
        rows += len(c.execute(sql, p).fetchall())
    return (time.perf_counter() - t0) * 1000, rows


def checksum(c, sql, params):
    h = hashlib.md5()
    for p in params:
        for r in c.execute(sql, p).fetchall():
            h.update(repr(r).encode())
    return h.hexdigest()


def plan_summary(plan):
    nodes, stack = [], [plan[0]["Plan"]]
    while stack:
        n = stack.pop()
        nodes.append(n["Node Type"] + (f" on {n['Relation Name']}" if "Relation Name" in n else "")
                     + (f" using {n['Index Name']}" if "Index Name" in n else ""))
        stack.extend(n.get("Plans", []))
    top = plan[0]["Plan"]
    return {"nodes": nodes, "shared_hit": top.get("Shared Hit Blocks"), "shared_read": top.get("Shared Read Blocks"),
            "temp_written": top.get("Temp Written Blocks"), "execution_ms": plan[0]["Execution Time"]}


def write_cost(c, table, sql, reps=5):
    times = []
    for _ in range(reps):
        with c.transaction(force_rollback=True):
            t0 = time.perf_counter()
            c.execute(sql)
            times.append((time.perf_counter() - t0) * 1000)
    return statistics.median(times)


def restart_cluster():
    for action in ("stop", "start"):
        subprocess.run(["bash", str(ROOT / "db" / "cluster.sh"), action], check=True, capture_output=True)


def run_scenario(c, sid, sc, url=None, cold=False):
    """Returns (results per variant, connection): a cold run restarts the server, so it hands back a new connection."""
    out, base_sum = {}, None
    for variant, ddl in sc["variants"].items():
        t0 = time.perf_counter()
        for d in ddl:
            c.execute(d)
        build_ms = (time.perf_counter() - t0) * 1000
        c.execute("ANALYZE")
        names = [d.split()[2] for d in ddl]
        size = sum(c.execute("SELECT pg_relation_size(%s::regclass)", [n]).fetchone()[0] for n in names)
        csum = checksum(c, sc["sql"], sc["params"])
        base_sum = base_sum or csum
        plan = c.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sc["sql"], sc["params"][0]).fetchone()[0]
        if cold:
            reps = []
            for _ in range(COLD_REPS):
                c.close()
                restart_cluster()
                c = psycopg.connect(url, autocommit=True)
                reps.append(sweep(c, sc["sql"], sc["params"]))
        else:
            for _ in range(WARMUP):
                sweep(c, sc["sql"], sc["params"])
            reps = [sweep(c, sc["sql"], sc["params"]) for _ in range(REPS)]
        ms = [r[0] for r in reps]
        q = statistics.quantiles(ms, n=4)
        out[variant] = dict(index_ddl=ddl, index_bytes=size, build_ms=build_ms, result_checksum=csum,
                            correct=csum == base_sum, plan=plan, plan_summary=plan_summary(plan), elapsed_ms=ms,
                            rows=reps[0][1], median_ms=statistics.median(ms), q1_ms=q[0], q3_ms=q[2],
                            min_ms=min(ms), max_ms=max(ms),
                            write_ms=write_cost(c, *sc["write"]) if "write" in sc and not cold else None)
        print(f"  {sid} {variant:22s} median {out[variant]['median_ms']:9.2f} ms  IQR [{q[0]:.2f}, {q[2]:.2f}]  "
              f"rows {reps[0][1]}  idx {size / 1024:.0f} KiB  correct={out[variant]['correct']}", flush=True)
        for n in names:
            c.execute(f"DROP INDEX {n}")
    return out, c


def decide(variants):
    b = variants["baseline"]
    for name, v in variants.items():
        if name == "baseline":
            v["decision"] = "baseline"
        elif not v["correct"]:
            v["decision"] = "void (checksum mismatch)"
        elif v["median_ms"] < b["median_ms"] and v["q3_ms"] < b["q1_ms"]:
            v["decision"] = "faster (IQRs disjoint)"
        elif v["q1_ms"] > b["q3_ms"]:
            v["decision"] = "slower (IQRs disjoint)"
        else:
            v["decision"] = "neutral (IQRs overlap)"


def environment(c):
    settings = dict(c.execute("SELECT name, setting FROM pg_settings WHERE name IN ('shared_buffers','work_mem',"
                              "'effective_cache_size','random_page_cost','jit','max_parallel_workers_per_gather',"
                              "'track_io_timing','TimeZone')").fetchall())
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    return {"pg_version": c.execute("SELECT version()").fetchone()[0], "settings": settings, "os": platform.platform(),
            "cpu": platform.processor(), "cpu_count": os.cpu_count(), "python": platform.python_version(), "git": rev}


def record(registry, sid, sc, profile, layout, env, variants, cold=False):
    scen_id = registry.execute(
        "INSERT INTO benchmark_scenarios (name, version, workload_id, question) VALUES (%s, 1, %s, %s) "
        "ON CONFLICT (name, version) DO UPDATE SET question = EXCLUDED.question RETURNING benchmark_scenario_id",
        [sid, sc["workload"], sc["question"]]).fetchone()[0]
    run_id = registry.execute(
        "INSERT INTO benchmark_runs (benchmark_scenario_id, scale_profile, is_synthetic, generator_seed, schema_revision, "
        "pg_version, environment, cache_protocol, warmup_count, repetitions) VALUES (%s, %s, true, %s, %s, %s, %s, %s, %s, %s) "
        "RETURNING benchmark_run_id",
        [scen_id, f"{profile}/{layout}" + ("/pg-cold" if cold else ""), SEED, env["git"], env["pg_version"],
         Jsonb({**env, "variants": {k: {x: v[x] for x in ("index_ddl", "index_bytes", "build_ms", "write_ms", "decision",
                                                          "median_ms", "q1_ms", "q3_ms", "plan_summary")}
                                    for k, v in variants.items()}}),
         "PG-cold/OS-warm: cluster restarted before each timed sweep, no warm-up; one sweep = all parameters once"
         if cold else "warm: PG and OS caches warm; one sweep = all parameters once",
         0 if cold else WARMUP, COLD_REPS if cold else REPS]).fetchone()[0]
    for name, v in variants.items():
        registry.execute("INSERT INTO benchmark_plans VALUES (%s, %s, %s, %s, %s)",
                         [run_id, name, "; ".join(v["index_ddl"]) or None, Jsonb(v["plan"]), v["result_checksum"]])
        with registry.cursor() as cur:
            cur.executemany("INSERT INTO benchmark_measurements (benchmark_run_id, variant, repetition, elapsed_ms, "
                            "rows_returned, shared_hit_blocks, shared_read_blocks, correctness_passed) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                            [(run_id, name, i + 1, ms, v["rows"], v["plan_summary"]["shared_hit"],
                              v["plan_summary"]["shared_read"], v["correct"]) for i, ms in enumerate(v["elapsed_ms"])])
    return run_id


def main(profiles, cold=False):
    results = []
    for profile in profiles:
        for layout in ("ordered", "shuffled"):
            p = PROFILES[profile]
            url = fresh_database(f"omnievidence_bench_{profile.lower()}_{layout}")
            migrate(url)
            with psycopg.connect(url, autocommit=True) as c:
                c.execute("DROP INDEX " + ", ".join(ADOPTED))
                baseline_is_index_free(c)
                for k, v in {**p, "seed": SEED / 1000, "layout": layout}.items():
                    c.execute("SELECT set_config(%s, %s, false)", [f"bench.{k}", str(v)])
                t0 = time.perf_counter()
                c.execute((ROOT / "benchmarks" / "scenarios" / "generate.sql").read_text())
                c.execute("VACUUM (ANALYZE)")
                # protocol v2 (2026-10-28): no autovacuum on the benchmarked tables, so background vacuum cannot land in a timed sweep
                for t in BENCHED:
                    c.execute(f"ALTER TABLE {t} SET (autovacuum_enabled = false)")
                counts = dict(c.execute(
                    "SELECT 'processing_runs', count(*) FROM processing_runs UNION ALL SELECT 'evaluation_runs', count(*) FROM evaluation_runs "
                    "UNION ALL SELECT 'metrics', count(*) FROM metrics UNION ALL SELECT 'import_jobs', count(*) FROM import_jobs").fetchall())
                print(f"{profile}/{layout}: generated {counts} in {time.perf_counter() - t0:.1f}s", flush=True)
                env = environment(c)
                all_sc = scenarios(p, random.Random(SEED))
                wanted = all_sc if layout == "ordered" else {"B4": all_sc["B4"]}  # layout only matters for B4
                for sid, sc in wanted.items():
                    variants, c = run_scenario(c, sid, sc, url, cold)
                    decide(variants)
                    with psycopg.connect(REGISTRY_URL, autocommit=True) as registry:
                        run_id = record(registry, sid, sc, profile, layout, env, variants, cold)
                    results.append(dict(run_id=run_id, scenario=sid, workload=sc["workload"], question=sc["question"],
                                        profile=profile, layout=layout, cold=cold, counts=counts, env=env,
                                        variants={k: {x: y for x, y in v.items() if x != "plan"} for k, v in variants.items()}))
    out = ROOT / "benchmarks" / "results" / f"run-{'cold-' if cold else ''}{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1, default=str))
    print(f"wrote {out}")


if __name__ == "__main__":
    args = sys.argv[1:]
    main([a for a in args if a != "--cold"] or ["S"], cold="--cold" in args)
