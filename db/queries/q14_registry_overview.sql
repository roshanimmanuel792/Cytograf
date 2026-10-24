-- Q14 / W12: dashboard headline counts (plain query; no materialized view until a latency target fails, see B7).
SELECT (SELECT count(*) FROM datasets) AS datasets,
       (SELECT count(*) FROM dataset_versions) AS versions,
       (SELECT count(*) FROM dataset_files) AS files,
       (SELECT coalesce(sum(byte_size), 0)::bigint FROM dataset_files) AS bytes,
       (SELECT count(*) FROM subjects) AS subjects,
       (SELECT coalesce(sum(n_spots_in_tissue), 0)::bigint FROM tissue_sections) AS spots,
       (SELECT count(*) FROM experiments) AS experiments,
       (SELECT count(*) FROM evaluation_runs WHERE status = 'succeeded') AS evaluation_runs,
       (SELECT count(*) FROM metrics) AS metrics,
       (SELECT count(*) FROM audit_events) AS audit_events,
       (SELECT count(*) FROM benchmark_measurements) AS benchmark_measurements
