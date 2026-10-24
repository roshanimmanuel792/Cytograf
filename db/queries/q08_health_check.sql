-- Q8 / W6: stale and failed imports, artifacts of unsucceeded runs, artifacts never used. as_of is a parameter, not now().
SELECT 'stale_import_job' AS finding, import_job_id AS id, status, started_at
FROM import_jobs WHERE status = 'running' AND started_at < %(as_of)s - %(stale_after)s
UNION ALL
SELECT 'failed_import_job', import_job_id, status, started_at
FROM import_jobs j WHERE status = 'failed'
  AND NOT EXISTS (SELECT 1 FROM import_jobs k WHERE k.idempotency_key = j.idempotency_key AND k.status = 'succeeded')
UNION ALL
SELECT 'artifact_of_unsucceeded_run', a.artifact_id, pr.status, pr.started_at
FROM artifacts a JOIN processing_runs pr ON pr.processing_run_id = a.processing_run_id WHERE pr.status <> 'succeeded'
UNION ALL
SELECT 'artifact_without_feature_set', a.artifact_id, NULL, a.created_at
FROM artifacts a WHERE NOT EXISTS (SELECT 1 FROM feature_sets fs WHERE fs.artifact_id = a.artifact_id)
ORDER BY 1, 2
