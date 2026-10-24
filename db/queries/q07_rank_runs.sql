-- Q7 / W5: rank runs within comparable tasks; direction from metric_definitions; ties share a rank.
WITH comparable AS (
  SELECT er.experiment_id, er.split_id, er.evaluation_run_id, fs.feature_family, mc.family AS model_family,
         m.metric_name, md.higher_is_better, m.value, m.n_subjects
  FROM metrics m
  JOIN metric_definitions md ON md.metric_name = m.metric_name
  JOIN evaluation_runs er    ON er.evaluation_run_id = m.evaluation_run_id AND er.status = 'succeeded'
  JOIN feature_sets fs       ON fs.feature_set_id = er.feature_set_id
  JOIN model_configs mc      ON mc.model_config_id = er.model_config_id
  WHERE m.metric_name = %(metric_name)s AND m.partition = 'test' AND m.fold IS NULL
)
SELECT experiment_id, split_id, evaluation_run_id, feature_family, model_family, metric_name, value, n_subjects,
       rank() OVER w AS rank_in_task,
       count(*) OVER (PARTITION BY experiment_id, split_id) AS runs_in_task,
       value - first_value(value) OVER w AS diff_from_best
FROM comparable
WINDOW w AS (PARTITION BY experiment_id, split_id ORDER BY CASE WHEN higher_is_better THEN -value ELSE value END)
ORDER BY experiment_id, split_id, rank_in_task, evaluation_run_id
