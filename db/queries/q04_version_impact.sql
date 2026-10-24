-- Q4 / W13: impact analysis. Everything derived from a dataset version, per experiment.
SELECT e.name AS experiment, count(DISTINCT a.artifact_id) AS artifacts, count(DISTINCT fs.feature_set_id) AS feature_sets,
       count(DISTINCT er.evaluation_run_id) AS evaluation_runs, count(m.metric_id) AS metrics
FROM processing_runs pr
JOIN artifacts a        ON a.processing_run_id = pr.processing_run_id
JOIN feature_sets fs    ON fs.artifact_id = a.artifact_id
JOIN evaluation_runs er ON er.feature_set_id = fs.feature_set_id
JOIN experiments e      ON e.experiment_id = er.experiment_id
LEFT JOIN metrics m     ON m.evaluation_run_id = er.evaluation_run_id
WHERE pr.dataset_version_id = %(dataset_version_id)s
GROUP BY e.name ORDER BY e.name
