-- Q9 / W7: files added, removed or changed between two dataset versions (FULL JOIN on relative_path).
SELECT coalesce(a.relative_path, b.relative_path) AS relative_path,
       CASE WHEN a.relative_path IS NULL THEN 'added'
            WHEN b.relative_path IS NULL THEN 'removed'
            ELSE 'changed' END AS change
FROM (SELECT relative_path, sha256 FROM dataset_files WHERE dataset_version_id = %(from_version)s) a
FULL JOIN (SELECT relative_path, sha256 FROM dataset_files WHERE dataset_version_id = %(to_version)s) b
  ON a.relative_path = b.relative_path
WHERE a.sha256 IS DISTINCT FROM b.sha256
ORDER BY change, relative_path
