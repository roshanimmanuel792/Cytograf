-- Q16 / W5: every metric of one experiment with its feature family, model and fold (NULL fold = aggregate).
SELECT e.name AS experiment, er.evaluation_run_id, fs.feature_family, fs.version AS feature_version, mc.family AS model,
       m.metric_name, m.fold, m.value, m.ci_low, m.ci_high, m.ci_method, m.n_subjects, m.n_observations,
       sa.subject_id, su.subject_key
FROM experiments e
JOIN evaluation_runs er ON er.experiment_id = e.experiment_id AND er.status = 'succeeded'
JOIN feature_sets fs    ON fs.feature_set_id = er.feature_set_id
JOIN model_configs mc   ON mc.model_config_id = er.model_config_id
JOIN metrics m          ON m.evaluation_run_id = er.evaluation_run_id
LEFT JOIN split_assignments sa ON sa.split_id = er.split_id AND sa.fold = m.fold AND sa.partition = 'test'
LEFT JOIN subjects su   ON su.subject_id = sa.subject_id
WHERE e.experiment_id = %(experiment_id)s
ORDER BY m.metric_name, fs.feature_family, m.fold NULLS LAST
