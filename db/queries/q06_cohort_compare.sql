-- Q6 / W15: patient-level comparison. Aggregate per subject first, then per group (no pseudo-replication).
WITH per_subject AS (
  SELECT su.subject_id, sl.value AS label_value, sum(ts.n_spots_in_tissue) AS spots
  FROM subjects su
  JOIN label_definitions ld ON ld.dataset_version_id = su.dataset_version_id AND ld.name = %(label_name)s
  JOIN subject_labels sl    ON sl.subject_id = su.subject_id AND sl.label_definition_id = ld.label_definition_id
  JOIN samples sa           ON sa.subject_id = su.subject_id
  JOIN tissue_sections ts   ON ts.sample_id = sa.sample_id
  WHERE su.dataset_version_id = %(dataset_version_id)s
  GROUP BY su.subject_id, sl.value
)
SELECT label_value, count(*) AS n_subjects,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY spots) AS median_spots_per_subject,
       min(spots) AS min_spots, max(spots) AS max_spots
FROM per_subject GROUP BY label_value ORDER BY label_value
