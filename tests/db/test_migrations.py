import psycopg

from conftest import fresh_database, migrate

TABLES = {
    "audit_events", "data_sources", "datasets", "dataset_versions", "dataset_files", "import_jobs",
    "subjects", "samples", "tissue_sections", "label_definitions", "label_values", "subject_labels",
    "pipeline_versions", "processing_runs", "artifacts", "feature_sets", "experiments", "splits", "split_assignments",
    "model_configs", "evaluation_runs", "metric_definitions", "metrics",
    "benchmark_scenarios", "benchmark_runs", "benchmark_plans", "benchmark_measurements",
}


def schema_objects(url):
    with psycopg.connect(url) as c:
        tables = {r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
        functions = {r[0] for r in c.execute(
            "SELECT proname FROM pg_proc WHERE pronamespace = 'public'::regnamespace")}
    return tables - {"alembic_version"}, functions


def test_upgrade_from_empty_downgrade_and_reupgrade():
    url = fresh_database("omnievidence_test_migrations")
    migrate(url)
    assert schema_objects(url) == (TABLES, {"audit_insert", "audit_status", "enforce_status_transition"})
    migrate(url, "downgrade", "base")
    assert schema_objects(url) == (set(), set())
    migrate(url)  # downgrade left nothing behind that blocks a clean re-run
    assert schema_objects(url)[0] == TABLES
