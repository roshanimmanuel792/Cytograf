-- Q15 / W9: latest run per (scenario, profile/layout) with per-variant median, IQR, index size and verdict.
-- Raw repetitions stay in benchmark_measurements; the summary was computed by benchmarks/run.py at record time.
WITH latest AS (
  SELECT DISTINCT ON (s.name, r.scale_profile) s.name AS scenario, s.workload_id, s.question, r.benchmark_run_id,
         r.scale_profile, r.environment
  FROM benchmark_runs r JOIN benchmark_scenarios s USING (benchmark_scenario_id)
  WHERE NOT r.environment ? 'void'  -- invalidated runs stay on record but are never summarized
  ORDER BY s.name, r.scale_profile, r.started_at DESC
)
SELECT l.scenario, l.workload_id, l.question, l.scale_profile, l.benchmark_run_id, v.key AS variant,
       (v.value ->> 'median_ms')::float8 AS median_ms, (v.value ->> 'q1_ms')::float8 AS q1_ms,
       (v.value ->> 'q3_ms')::float8 AS q3_ms, (v.value ->> 'index_bytes')::bigint AS index_bytes,
       v.value ->> 'decision' AS decision, v.value -> 'plan_summary' -> 'nodes' AS plan_nodes,
       (v.value ->> 'recovered')::int AS recovered, (v.value ->> 'registrations')::int AS registrations,  -- B5 only
       (SELECT count(*) FROM benchmark_measurements m WHERE m.benchmark_run_id = l.benchmark_run_id AND m.variant = v.key) AS reps
FROM latest l CROSS JOIN LATERAL jsonb_each(l.environment -> 'variants') v
ORDER BY l.scenario, l.scale_profile, (v.key <> 'baseline'), v.key
