-- Q1 / W1: register a dataset version idempotently by content checksum.
-- Returns (dataset_version_id, created). Under concurrency the fallback SELECT can see 0 rows
-- (it uses the statement's snapshot); the caller then re-runs the fallback SELECT as a new statement.
WITH ins AS (
  INSERT INTO dataset_versions (dataset_id, version_label, content_checksum)
  VALUES (%(dataset_id)s, %(version_label)s, %(content_checksum)s)
  ON CONFLICT (dataset_id, content_checksum) DO NOTHING
  RETURNING dataset_version_id, true AS created
)
SELECT dataset_version_id, created FROM ins
UNION ALL
SELECT dataset_version_id, false FROM dataset_versions
WHERE dataset_id = %(dataset_id)s AND content_checksum = %(content_checksum)s AND NOT EXISTS (SELECT 1 FROM ins)
