-- Q1b / W1: recompute the manifest checksum in SQL (sha256 over "path<TAB>sha<LF>" sorted bytewise) and compare.
SELECT dv.dataset_version_id,
       encode(sha256(convert_to(string_agg(f.relative_path || E'\t' || f.sha256 || E'\n', '' ORDER BY f.relative_path COLLATE "C"), 'UTF8')), 'hex')
         = dv.content_checksum AS manifest_matches,
       count(*) AS n_files, sum(f.byte_size) AS total_bytes
FROM dataset_versions dv JOIN dataset_files f ON f.dataset_version_id = dv.dataset_version_id
WHERE dv.dataset_version_id = %(dataset_version_id)s
GROUP BY dv.dataset_version_id, dv.content_checksum
