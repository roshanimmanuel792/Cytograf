"""M3 importer against a miniature GEO-shaped directory (SYNTHETIC files, real file formats)."""
import gzip

import psycopg
import pytest

from omnievidence import ingest

SERIES = (
    '!Sample_title\t"A-1"\t"B-2"\n'
    '!Sample_geo_accession\t"GSM1"\t"GSM2"\n'
    '!Sample_characteristics_ch1\t"tissue: Oropharynx"\t"tissue: Larynx"\n'
    '!Sample_characteristics_ch1\t"response status: Responder"\t"response status: Non-Responder"\n'
)


def make_series(root, accession):
    root.mkdir()
    with gzip.open(root / f"{accession}_series_matrix.txt.gz", "wt") as f:
        f.write(SERIES)
    for gsm, in_tissue in (("GSM1", [1, 1, 0]), ("GSM2", [1, 0, 0])):
        (root / gsm).mkdir()
        with gzip.open(root / gsm / f"{gsm}_tissue_positions_list.csv.gz", "wt") as f:
            f.writelines(f"BC{i},{t},0,{i},10,{i * 10}\n" for i, t in enumerate(in_tissue))
    return root


def count(url, sql, params):
    with psycopg.connect(url) as c:
        return c.execute(sql, params).fetchone()[0]


def test_register_is_idempotent_and_parses_metadata(db_url, tmp_path):
    raw = make_series(tmp_path / "raw", "GSE-T1")
    vid, created = ingest.register(raw, "GSE-T1", "v1", db_url)
    assert created
    again = ingest.register(raw, "GSE-T1", "v1-again", db_url)
    assert again == (vid, False)
    with psycopg.connect(db_url) as c:
        assert c.execute("SELECT count(*) FROM dataset_files WHERE dataset_version_id = %s", [vid]).fetchone() == (3,)
        assert c.execute("SELECT sa.sample_key, sa.tissue_site, ts.n_spots_in_tissue, sl.value FROM subjects su "
                         "JOIN samples sa USING (subject_id) JOIN tissue_sections ts USING (sample_id) "
                         "JOIN subject_labels sl USING (subject_id) WHERE su.dataset_version_id = %s ORDER BY 1",
                         [vid]).fetchall() == [("A-1", "Oropharynx", 2, "Responder"), ("B-2", "Larynx", 1, "Non-Responder")]
        # the SQL recomputation of the manifest checksum agrees with Python's
        assert c.execute("SELECT manifest_matches FROM (" + ingest.query("q01b_verify_manifest") + ") q",
                         {"dataset_version_id": vid}).fetchone() == (True,)


def test_failure_mid_registration_rolls_back_and_retry_succeeds(db_url, tmp_path, monkeypatch):
    raw = make_series(tmp_path / "raw", "GSE-T2")
    real = ingest.insert_metadata
    monkeypatch.setattr(ingest, "insert_metadata", lambda *a: (_ for _ in ()).throw(RuntimeError("injected")))
    with pytest.raises(RuntimeError, match="injected"):
        ingest.register(raw, "GSE-T2", "v1", db_url)
    acc = {"a": "GSE-T2"}
    assert count(db_url, "SELECT count(*) FROM dataset_versions JOIN datasets USING (dataset_id) WHERE accession = %(a)s", acc) == 0
    assert count(db_url, "SELECT count(*) FROM import_jobs JOIN datasets USING (dataset_id) "
                         "WHERE accession = %(a)s AND status = 'failed' AND error_summary LIKE '%%injected%%'", acc) == 1
    monkeypatch.setattr(ingest, "insert_metadata", real)
    vid, created = ingest.register(raw, "GSE-T2", "v1", db_url)  # same idempotency key: allowed after a failure
    assert created and count(db_url, "SELECT count(*) FROM import_jobs JOIN datasets USING (dataset_id) "
                                     "WHERE accession = %(a)s", acc) == 2
