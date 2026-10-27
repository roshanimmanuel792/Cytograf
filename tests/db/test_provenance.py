"""Slice B: provenance/experiment constraints and the lineage, ranking, health, ops and audit queries.

Rows come from data/fixtures/synthetic_provenance.sql (SYNTHETIC: metric values are placeholders, not results).
"""
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from conftest import query

UTC = timezone.utc
V2 = "INSERT INTO dataset_versions (dataset_id, version_label, content_checksum) VALUES (1, 'v2', repeat('e', 64));"

CASES = [
    ("subject from another dataset version in a split (composite FK)",
     V2 + "INSERT INTO subjects (dataset_version_id, subject_key) SELECT dataset_version_id, 'P-OTHER' FROM dataset_versions WHERE version_label = 'v2';"
     "INSERT INTO split_assignments SELECT 1, 1, 0, subject_id, 'train' FROM subjects WHERE subject_key = 'P-OTHER'", "23503"),
    ("subject in train and test in the same fold (PK)",
     "INSERT INTO split_assignments VALUES (1, 1, 0, 1, 'train')", "23505"),
    ("subject tested twice in one split (partial unique)",
     "UPDATE split_assignments SET partition = 'test' WHERE split_id = 1 AND fold = 1 AND subject_id = 1", "23505"),
    ("spot-level split strategy is not allowed",
     "INSERT INTO splits (experiment_id, dataset_version_id, strategy, n_folds) VALUES (1, 1, 'random_spots', 5)", "23514"),
    ("evaluation on a feature set from another dataset version (composite FK)",
     V2 + "INSERT INTO evaluation_runs (experiment_id, split_id, model_config_id, feature_set_id, dataset_version_id, code_revision, environment) "
     "SELECT 1, 1, 1, 1, dataset_version_id, 'def5678', '{}' FROM dataset_versions WHERE version_label = 'v2'", "23503"),
    ("second live evaluation of the same config (partial unique)",
     "INSERT INTO evaluation_runs (experiment_id, split_id, model_config_id, feature_set_id, dataset_version_id, code_revision, environment) "
     "VALUES (1, 1, 1, 1, 1, 'abc1234', '{}')", "23505"),
    ("terminal processing run cannot change",
     "UPDATE processing_runs SET log_ref = 'x' WHERE processing_run_id = 1", "23514"),
    ("duplicate aggregate metric (NULLS NOT DISTINCT)",
     "INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects) VALUES (1, 'roc_auc', 'test', NULL, 0.9, 8)", "23505"),
    ("NaN metric value",
     "INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects) VALUES (1, 'roc_auc', 'test', 0, 'NaN', 1)", "23514"),
    ("metric without independent-unit count",
     "INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, n_subjects) VALUES (1, 'roc_auc', 'test', 1, 0.5, 0)", "23514"),
    ("CI not containing the value",
     "INSERT INTO metrics (evaluation_run_id, metric_name, partition, fold, value, ci_low, ci_high, ci_method, n_subjects) "
     "VALUES (1, 'roc_auc', 'test', 2, 0.5, 0.6, 0.9, 'bootstrap', 1)", "23514"),
    ("delete an artifact that has feature sets (RESTRICT)",
     "DELETE FROM artifacts WHERE artifact_id = 1", "23001"),
    ("synthetic benchmark run without seed",
     "INSERT INTO benchmark_scenarios (name, version, workload_id, question) VALUES ('s', 1, 'W3', 'q');"
     "INSERT INTO benchmark_runs (benchmark_scenario_id, scale_profile, is_synthetic, schema_revision, pg_version, environment, cache_protocol, warmup_count, repetitions) "
     "SELECT benchmark_scenario_id, 'S', true, 'r', '18', '{}', 'warm', 2, 5 FROM benchmark_scenarios WHERE name = 's'", "23514"),
]


@pytest.mark.parametrize("label,stmt,sqlstate", CASES, ids=[c[0] for c in CASES])
def test_rejected(conn, label, stmt, sqlstate):
    with pytest.raises(psycopg.Error) as exc, conn.transaction():
        conn.execute(stmt)
    assert exc.value.sqlstate == sqlstate, exc.value


def test_app_cannot_rewrite_metrics(conn):
    conn.execute("SET ROLE omnievidence_app")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
        conn.execute("UPDATE metrics SET value = 1 WHERE metric_id = 1")


def test_q03_forward_lineage(conn):
    rows = conn.execute(query("q03_metric_lineage"), {"metric_id": 1}).fetchall()
    assert len(rows) == 1
    r = rows[0]
    assert (r[1], r[2], r[3], r[4], r[5], r[6], r[8], r[9]) == (
        "roc_auc", 0.5, 8, 1, "abc1234", "logistic_regression", "leave_one_subject_out", 8)
    assert (r[10], r[12], r[15], r[16], r[18], r[20]) == (
        "expression", "artifacts/synthetic.h5ad", "synthetic-qc", "0.0.1", "v1-small-files", "GSE301720")


def test_q03_unknown_metric_has_no_lineage(conn):
    assert conn.execute(query("q03_metric_lineage"), {"metric_id": 999}).fetchall() == []


def test_q04_impact_excludes_unused_artifact(conn):
    assert conn.execute(query("q04_version_impact"), {"dataset_version_id": 1}).fetchall() == [
        ("synthetic-loso-demo", 1, 2, 2, 4)]


def test_q07_rank_respects_direction_and_ties(conn):
    auc = conn.execute(query("q07_rank_runs"), {"metric_name": "roc_auc"}).fetchall()
    assert [(r[2], r[8], r[9]) for r in auc] == [(1, 1, 2), (2, 1, 2)]  # tie: same rank
    loss = conn.execute(query("q07_rank_runs"), {"metric_name": "log_loss"}).fetchall()
    assert [(r[2], r[8]) for r in loss] == [(2, 1), (1, 2)]              # lower is better
    assert loss[1][10] == pytest.approx(0.1)


def test_q08_health_check(conn):
    conn.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'stale'), (1, 'failing')")
    conn.execute("UPDATE import_jobs SET status = 'running', started_at = '2026-10-20 00:00+00' WHERE idempotency_key IN ('stale', 'failing')")
    conn.execute("UPDATE import_jobs SET status = 'failed', finished_at = now(), error_summary = 'SYNTHETIC' WHERE idempotency_key = 'failing'")
    ids = dict(conn.execute("SELECT idempotency_key, import_job_id FROM import_jobs").fetchall())
    rows = conn.execute(query("q08_health_check"),
                        {"as_of": datetime(2026, 10, 21, 12, tzinfo=UTC), "stale_after": timedelta(hours=6)}).fetchall()
    assert [(r[0], r[1]) for r in rows] == [
        ("artifact_without_feature_set", 2), ("failed_import_job", ids["failing"]), ("stale_import_job", ids["stale"])]


def test_q10_ops_series(conn):
    rows = conn.execute(query("q10_ops_series"), {
        "from_ts": datetime(2026, 10, 21, tzinfo=UTC), "to_ts": datetime(2026, 10, 22, tzinfo=UTC),
        "bucket": timedelta(hours=1)}).fetchall()
    assert rows == [
        ("evaluation", datetime(2026, 10, 21, 11, tzinfo=UTC), "succeeded", 2, 90.0),
        ("processing", datetime(2026, 10, 21, 10, tzinfo=UTC), "succeeded", 1, 1800.0)]


def test_q12_audit_rollup_written_by_trigger(conn):
    rows = conn.execute(query("q12_audit_rollup")).fetchall()
    # insert counts also include rows other tests commit to the shared test DB, so only their presence is asserted
    assert {"subjects", "dataset_files", "split_assignments", "artifacts", "feature_sets", "metrics"} <= {
        t for t, action, _ in rows if action == "insert"}
    assert [r for r in rows if r[1].startswith("status:")] == [
        ("evaluation_runs", "status:pending", 2), ("evaluation_runs", "status:running", 2), ("evaluation_runs", "status:succeeded", 2),
        ("import_jobs", "status:pending", 1), ("import_jobs", "status:running", 1), ("import_jobs", "status:succeeded", 1),
        ("processing_runs", "status:pending", 1), ("processing_runs", "status:running", 1), ("processing_runs", "status:succeeded", 1)]


def test_q13_split_coverage(conn):
    assert conn.execute(query("q13_split_coverage"), {"split_id": 1}).fetchone() == (
        1, "leave_one_subject_out", 8, 8, 8, 8, True)


def test_q18_reproducibility_manifest(conn):
    _, m, sha = conn.execute(query("q18_reproducibility_manifest"), {"evaluation_run_id": 1}).fetchone()
    assert m["dataset"]["accession"] == "GSE301720" and m["feature_set"]["family"] == "expression"
    folds = m["split"]["folds"]
    assert len(folds) == 8
    tested = [k for f in folds.values() for k in f["test"]]
    assert sorted(tested) == sorted(set(tested)) and len(tested) == 8  # LOSO: every subject held out exactly once
    assert all(not set(f["test"]) & set(f["train"]) for f in folds.values())
    # the hash covers inputs only: stable on re-query, and differs for run 2 (other feature set)
    assert conn.execute(query("q18_reproducibility_manifest"), {"evaluation_run_id": 1}).fetchone()[2] == sha
    assert conn.execute(query("q18_reproducibility_manifest"), {"evaluation_run_id": 2}).fetchone()[2] != sha
    assert conn.execute(query("q18_reproducibility_manifest"), {"evaluation_run_id": 999}).fetchone() is None
