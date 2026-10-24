-- Q5 / W4: cohort summary per label value and tissue site with GROUPING SETS subtotals.
-- grouping() separates subtotal rows ('(all)') from subjects whose label is genuinely missing ('(missing)').
WITH lab AS (
  SELECT su.subject_id, sl.value AS label_value
  FROM subjects su
  LEFT JOIN label_definitions ld ON ld.dataset_version_id = su.dataset_version_id AND ld.name = %(label_name)s
  LEFT JOIN subject_labels sl    ON sl.subject_id = su.subject_id AND sl.label_definition_id = ld.label_definition_id
  WHERE su.dataset_version_id = %(dataset_version_id)s
), per_sample AS (
  SELECT lab.subject_id, lab.label_value, sa.sample_id, sa.tissue_site,
         count(ts.section_id) AS n_sections, sum(ts.n_spots_in_tissue) AS n_spots,
         count(ts.section_id) FILTER (WHERE ts.slide_key IS NULL) AS n_slide_unknown
  FROM lab JOIN samples sa ON sa.subject_id = lab.subject_id
  LEFT JOIN tissue_sections ts ON ts.sample_id = sa.sample_id
  GROUP BY lab.subject_id, lab.label_value, sa.sample_id, sa.tissue_site
)
SELECT CASE WHEN grouping(label_value) = 1 THEN '(all)' ELSE coalesce(label_value, '(missing)') END AS label,
       CASE WHEN grouping(tissue_site) = 1 THEN '(all)' ELSE tissue_site END AS tissue_site,
       count(DISTINCT subject_id) AS n_subjects, count(*) AS n_samples, sum(n_sections) AS n_sections,
       sum(n_spots) AS n_spots, sum(n_slide_unknown) AS n_slide_unknown
FROM per_sample
GROUP BY GROUPING SETS ((label_value, tissue_site), (label_value), ())
ORDER BY grouping(label_value), label, grouping(tissue_site), tissue_site
