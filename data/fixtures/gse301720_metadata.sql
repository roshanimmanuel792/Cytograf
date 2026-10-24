-- Deterministic GSE301720 metadata fixture (REAL values from docs/dataset-audit.md: registry, 25 small-file checksums,
-- 8 subjects, labels, tissue sites, in-tissue spot counts). Assumes a freshly migrated, empty database.
BEGIN;
INSERT INTO data_sources (name, base_url, terms_ref, terms_verified_on) VALUES ('NCBI GEO','https://www.ncbi.nlm.nih.gov/geo/','https://www.ncbi.nlm.nih.gov/home/about/policies/','2026-10-21');
INSERT INTO datasets (source_id, accession, title) VALUES (1,'GSE301720','Integrated single-cell and spatial analysis ... HNSCC ICB response');
INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1,'GSE301720@small-files');
UPDATE import_jobs SET status='running', started_at=now() WHERE import_job_id=1;
INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1,'v1-small-files','9763a9f6901090bdff126a1859674eea3293f9a63755f2fcd2ab181f50aeae40');
INSERT INTO dataset_files (dataset_version_id, relative_path, role, format, sha256, byte_size) VALUES
(1,'GSM9087747/GSM9087747_CK17-5_barcodes.tsv.gz','barcodes','gzip','235e8f7a062ba30bdefd227229aa293ce44905323d940d23f16caa3a08c6a6c6',13165),
(1,'GSM9087747/GSM9087747_CK17-5_features.tsv.gz','features','gzip','7698a2517652ca93ffd797166e67d739a8d415e44e1e62e5b0646c6216b6fc51',155265),
(1,'GSM9087747/GSM9087747_CK17-5_scalefactors_json.json.gz','scalefactors','gzip','e5e454ffdb9b7258187cfa0c8f9f5a72c40b5ad8867c3830bb21a2881ed51ef7',161),
(1,'GSM9087747/GSM9087747_CK17-5_tissue_positions_list.csv.gz','positions','gzip','8391e220301aea52f771e06e43ed15578aca6df0ff82e003af1a35786b0282c7',70739),
(1,'GSM9087748/GSM9087748_CK17-7_barcodes.tsv.gz','barcodes','gzip','8d6659257a117575c4dae698f044485623c62b8d7f15bca64077b8c3a93205ef',16954),
(1,'GSM9087748/GSM9087748_CK17-7_scalefactors_json.json.gz','scalefactors','gzip','4b285167b443cbb7068cc9c88e3aa0b299e17ba095806a0b0e19ff27e65d30de',162),
(1,'GSM9087748/GSM9087748_CK17-7_tissue_positions_list.csv.gz','positions','gzip','b6461e9904dcb88e63027f201a18826926615627853f0d8bb3ab64c6dbb52b89',71102),
(1,'GSM9087749/GSM9087749_CK17-12-E6_barcodes.tsv.gz','barcodes','gzip','a2a77ca12b8fb3713ffc37a7dce22ba2f79d713fa7e695d40e81c28d04c60781',15076),
(1,'GSM9087749/GSM9087749_CK17-12-E6_scalefactors_json.json.gz','scalefactors','gzip','4a421b1aad00d4c2b18a435e5728c158b712d69c647795a27c89cdea635b490a',166),
(1,'GSM9087749/GSM9087749_CK17-12-E6_tissue_positions_list.csv.gz','positions','gzip','3fb6304984b12def4c6b5bb2f3a276c01da4ed4d889d12888363ba29eafa9b10',54951),
(1,'GSM9087750/GSM9087750_CK17-19_barcodes.tsv.gz','barcodes','gzip','9f0c162191331472e2188ec6457e7eb928ff0505b046bde30f727fa0f525e8be',14546),
(1,'GSM9087750/GSM9087750_CK17-19_scalefactors_json.json.gz','scalefactors','gzip','3d74e2857fcda33710189202d40c67664bcc140f9efa12809cd4a1665fdb36b7',164),
(1,'GSM9087750/GSM9087750_CK17-19_tissue_positions_list.csv.gz','positions','gzip','4b4281972994c84976bfd958b6fd8a92f45185ab114765bc99d572a2d6f0a9b9',54815),
(1,'GSM9087751/GSM9087751_CK17-25_barcodes.tsv.gz','barcodes','gzip','87d64b21dcb9eacfdae072fcaa26ae4c03987ddf3ad35068a3b9b1721e34422a',16953),
(1,'GSM9087751/GSM9087751_CK17-25_scalefactors_json.json.gz','scalefactors','gzip','123a9e2af1617b2fbf421ef60a1377f3b68bfd1bc8a3c9bac036e04a4c3e2891',163),
(1,'GSM9087751/GSM9087751_CK17-25_tissue_positions_list.csv.gz','positions','gzip','5a88eb8aaf4813e151e2652e571bc08db5afaa5ac0add6117733b77891c5ac78',55015),
(1,'GSM9087752/GSM9087752_CK17-129-4_barcodes.tsv.gz','barcodes','gzip','f3dd9cb943307b579939f1d40f416e0feb2d0c938c21a168ba730da89f81ce9e',9686),
(1,'GSM9087752/GSM9087752_CK17-129-4_scalefactors_json.json.gz','scalefactors','gzip','2076856367735f7c03617196a374f592110ccb3df713d61676b7e03939fd83f1',166),
(1,'GSM9087752/GSM9087752_CK17-129-4_tissue_positions_list.csv.gz','positions','gzip','ebd226686c768430140f3fdcb5a91fd0996f048cfe149de7a68bea2f8ee98278',54966),
(1,'GSM9087753/GSM9087753_CK17-159-2_barcodes.tsv.gz','barcodes','gzip','029d3f20ee26c87f3a86f08e2179eda2b52eb69e4d12ab8480c943adf54ad84e',8991),
(1,'GSM9087753/GSM9087753_CK17-159-2_scalefactors_json.json.gz','scalefactors','gzip','a5f68ddfba5900652d67aedf91b8030d3f9b6ffacdb4f852b7f9b4f4d863a0d5',166),
(1,'GSM9087753/GSM9087753_CK17-159-2_tissue_positions_list.csv.gz','positions','gzip','cde2335c39cb2356f64d46d81612c42597f811eacb2aa1c635a10c36d9f46961',55182),
(1,'GSM9087754/GSM9087754_CK17-208_barcodes.tsv.gz','barcodes','gzip','a1b3dc05e90007ad53c3cecdbd4ab00d1622827e4e5d15a98bd0870d2e4eb9b0',15098),
(1,'GSM9087754/GSM9087754_CK17-208_scalefactors_json.json.gz','scalefactors','gzip','e54d613013e00de05f9eac23fce7d2727c0bb556cee681a46e8ebdf72ec0caa9',164),
(1,'GSM9087754/GSM9087754_CK17-208_tissue_positions_list.csv.gz','positions','gzip','98613d5457a68036120248b85265104c06ad5821e15969d39d81e68aa20ed206',54740);
UPDATE import_jobs SET status='succeeded', dataset_version_id=1, finished_at=now() WHERE import_job_id=1;
INSERT INTO label_definitions (dataset_version_id, name, granularity, source_field) VALUES (1,'response status','subject','!Sample_characteristics_ch1 response status');
INSERT INTO label_values VALUES (1,'Responder'),(1,'Non-Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087747');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (1,'CK17-5','GSM9087747','Oropharynx');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (1,'S1','visium_v1_array',2261);
INSERT INTO subject_labels VALUES (1,1,1,'Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087748');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (2,'CK17-7','GSM9087748','Oropharynx');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (2,'S1','visium_v1_array',2948);
INSERT INTO subject_labels VALUES (2,1,1,'Non-Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087749');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (3,'CK17-12-E6','GSM9087749','Oropharynx');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (3,'S1','visium_v1_array',2606);
INSERT INTO subject_labels VALUES (3,1,1,'Non-Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087750');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (4,'CK17-19','GSM9087750','Oropharynx');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (4,'S1','visium_v1_array',2511);
INSERT INTO subject_labels VALUES (4,1,1,'Non-Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087751');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (5,'CK17-25','GSM9087751','Nasal Cavity');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (5,'S1','visium_v1_array',2945);
INSERT INTO subject_labels VALUES (5,1,1,'Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087752');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (6,'CK17-129-4','GSM9087752','Oropharynx');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (6,'S1','visium_v1_array',1642);
INSERT INTO subject_labels VALUES (6,1,1,'Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087753');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (7,'CK17-159-2','GSM9087753','Oropharynx');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (7,'S1','visium_v1_array',1526);
INSERT INTO subject_labels VALUES (7,1,1,'Responder');
INSERT INTO subjects (dataset_version_id, subject_key) VALUES (1,'P-GSM9087754');
INSERT INTO samples (subject_id, sample_key, source_accession, tissue_site) VALUES (8,'CK17-208','GSM9087754','Oral Cavity');
INSERT INTO tissue_sections (sample_id, section_key, coordinate_system, n_spots_in_tissue) VALUES (8,'S1','visium_v1_array',2608);
INSERT INTO subject_labels VALUES (8,1,1,'Non-Responder');
COMMIT;
