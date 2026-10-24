-- Q3 / W3: forward lineage of one metric to its inputs, config, code and dataset version (9 PK joins).
SELECT m.metric_id, m.metric_name, m.value, m.n_subjects,
       er.evaluation_run_id, er.code_revision AS eval_revision,
       mc.family AS model_family, left(mc.config_hash, 12) AS model_cfg,
       s.strategy, s.n_folds,
       fs.feature_family, fs.version AS fs_version,
       a.uri AS artifact_uri, left(a.sha256, 12) AS artifact_sha,
       pr.processing_run_id, pv.pipeline_name, pv.version AS pipeline_version, pv.code_revision AS pipeline_revision,
       dv.version_label, left(dv.content_checksum, 12) AS content_checksum, d.accession
FROM metrics m
JOIN evaluation_runs er  ON er.evaluation_run_id = m.evaluation_run_id
JOIN model_configs mc    ON mc.model_config_id = er.model_config_id
JOIN splits s            ON s.split_id = er.split_id
JOIN feature_sets fs     ON fs.feature_set_id = er.feature_set_id
JOIN artifacts a         ON a.artifact_id = fs.artifact_id
JOIN processing_runs pr  ON pr.processing_run_id = a.processing_run_id
JOIN pipeline_versions pv ON pv.pipeline_version_id = pr.pipeline_version_id
JOIN dataset_versions dv ON dv.dataset_version_id = pr.dataset_version_id
JOIN datasets d          ON d.dataset_id = dv.dataset_id
WHERE m.metric_id = %(metric_id)s
