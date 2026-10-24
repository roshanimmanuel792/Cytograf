-- Q2 / W2: latest import attempt per idempotency key for a dataset accession.
SELECT DISTINCT ON (j.idempotency_key)
       j.idempotency_key, j.status, j.dataset_version_id, j.started_at IS NOT NULL AS started,
       j.finished_at - j.started_at AS duration, j.error_summary
FROM import_jobs j JOIN datasets d ON d.dataset_id = j.dataset_id
WHERE d.accession = %(accession)s
ORDER BY j.idempotency_key, j.requested_at DESC, j.import_job_id DESC
