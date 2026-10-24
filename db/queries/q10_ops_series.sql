-- Q10 / W8: run counts and median duration per time bucket (date_bin, ordered-set aggregate with FILTER). Session TimeZone must be UTC.
SELECT kind, date_bin(%(bucket)s, started_at, %(from_ts)s) AS bucket, status, count(*) AS n,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM finished_at - started_at))
         FILTER (WHERE finished_at IS NOT NULL) AS median_seconds
FROM (SELECT 'processing' AS kind, started_at, finished_at, status FROM processing_runs
      UNION ALL
      SELECT 'evaluation', started_at, finished_at, status FROM evaluation_runs) r
WHERE started_at >= %(from_ts)s AND started_at < %(to_ts)s
GROUP BY kind, bucket, status ORDER BY kind, bucket, status
