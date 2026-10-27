-- Q18 / W3: reproducibility manifest of one evaluation run: every input needed to re-run it, as one JSON document.
-- Natural keys only (accession, version label, checksums, subject keys), never surrogate ids, so the manifest and its
-- sha256 are identical in any database holding the same provenance (e.g. a restored backup). Outputs (metrics) and
-- timestamps are excluded: two runs with the same recipe get the same manifest_sha256.
WITH run AS (
  SELECT er.*, mc.family, mc.config AS model_config, mc.config_hash AS model_config_hash,
         s.strategy, s.n_folds, s.seed, s.config AS split_config,
         fs.feature_family, fs.version AS fs_version, fs.definition, fs.n_features,
         a.artifact_type, a.uri, a.format, a.sha256 AS artifact_sha256, a.byte_size,
         pr.config AS processing_config, pr.config_hash AS processing_config_hash,
         pv.pipeline_name, pv.version AS pipeline_version, pv.code_revision AS pipeline_revision,
         pv.environment AS pipeline_environment,
         dv.version_label, dv.content_checksum, d.accession, e.task_definition, ld.name AS label_name
  FROM evaluation_runs er
  JOIN model_configs mc     ON mc.model_config_id = er.model_config_id
  JOIN splits s             ON s.split_id = er.split_id
  JOIN feature_sets fs      ON fs.feature_set_id = er.feature_set_id
  JOIN artifacts a          ON a.artifact_id = fs.artifact_id
  JOIN processing_runs pr   ON pr.processing_run_id = a.processing_run_id
  JOIN pipeline_versions pv ON pv.pipeline_version_id = pr.pipeline_version_id
  JOIN dataset_versions dv  ON dv.dataset_version_id = er.dataset_version_id
  JOIN datasets d           ON d.dataset_id = dv.dataset_id
  JOIN experiments e        ON e.experiment_id = er.experiment_id
  LEFT JOIN label_definitions ld ON ld.label_definition_id = e.label_definition_id
  WHERE er.evaluation_run_id = %(evaluation_run_id)s
),
folds AS (  -- {"0": {"test": ["P1"], "train": [...]}, ...}: subject keys per fold and partition, sorted
  SELECT jsonb_object_agg(fold, parts) AS folds
  FROM (SELECT fold, jsonb_object_agg(partition, subjects) AS parts
        FROM (SELECT sa.fold, sa.partition, jsonb_agg(sub.subject_key ORDER BY sub.subject_key) AS subjects
              FROM split_assignments sa JOIN subjects sub ON sub.subject_id = sa.subject_id
              WHERE sa.split_id = (SELECT split_id FROM run)
              GROUP BY sa.fold, sa.partition) p
        GROUP BY fold) f
),
manifest AS (
  SELECT jsonb_build_object(
    'dataset', jsonb_build_object('accession', accession, 'version_label', version_label, 'content_checksum', content_checksum),
    'experiment', jsonb_build_object('task_definition', task_definition, 'label', label_name),
    'pipeline', jsonb_build_object('name', pipeline_name, 'version', pipeline_version, 'code_revision', pipeline_revision,
                                   'environment', pipeline_environment, 'config', processing_config,
                                   'config_hash', processing_config_hash),
    'artifact', jsonb_build_object('type', artifact_type, 'uri', uri, 'format', format, 'sha256', artifact_sha256,
                                   'byte_size', byte_size),
    'feature_set', jsonb_build_object('family', feature_family, 'version', fs_version, 'definition', definition,
                                      'n_features', n_features),
    'split', jsonb_build_object('strategy', strategy, 'n_folds', n_folds, 'seed', seed, 'config', split_config,
                                'folds', (SELECT folds FROM folds)),
    'model', jsonb_build_object('family', family, 'config', model_config, 'config_hash', model_config_hash),
    'evaluation', jsonb_build_object('code_revision', code_revision, 'environment', environment)
  ) AS m, evaluation_run_id
  FROM run
)
SELECT evaluation_run_id, m AS manifest, encode(sha256(convert_to(m::text, 'UTF8')), 'hex') AS manifest_sha256
FROM manifest
