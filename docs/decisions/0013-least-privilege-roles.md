# D13. Least-privilege roles and append-only provenance

- **Status:** accepted, 2026-10-27. Implemented in migration `0004_least_privilege`.

## Context
A review of the privileges after migrations 0001–0003 found four gaps:
1. `omnievidence_app` had table-wide UPDATE on `import_jobs`, `processing_runs` and `evaluation_runs`. The lifecycle trigger blocks edits to *terminal* rows only, so while a run was pending or running the app could change its `config_hash`, `feature_set_id` or `code_revision`.
2. The site export, a pure read path, ran as `omnievidence_app`, which can INSERT everywhere.
3. `ingest` and `spatialrx` connected as the `postgres` superuser, so none of the role's limits applied to the real writers.
4. Because of gap 3, a latent bug went unnoticed. `spatialrx` registered its pipeline with `ON CONFLICT (pipeline_name, version) DO UPDATE SET code_revision = …`, so re-running it at a new commit would have rewritten the code revision of every earlier processing run. The dev registry had only one revision, so no data was affected.

## Decision
- New role `omnievidence_reader` with SELECT only. The site export uses it.
- The app role's UPDATE is limited to lifecycle columns: `status, started_at, finished_at, error_summary`, plus `dataset_version_id` (import jobs) and `log_ref` (processing runs).
- `EXECUTE` on `audit_status()` and `enforce_status_transition()` is revoked from PUBLIC. Triggers still fire, because trigger firing does not check EXECUTE.
- `ingest` and `spatialrx` `SET ROLE omnievidence_app` before writing. Upserts that only served to return an id (`DO UPDATE SET x = x`) became `DO NOTHING` followed by a `SELECT`, which needs no UPDATE privilege.
- Each code revision is its own pipeline version (`1.0.0+<rev>`, SemVer build metadata). Pipeline versions are append-only, and the database enforces this because the app role has no UPDATE on them.

## Consequences
- Rewriting provenance through the app is now a privilege error, not a code-review question. Tests: `TestAppRole`, `TestReaderRole` in `tests/db/test_constraints.py`.
- Audit rows record `session_user` (the login role) as `actor`; since 0006 (D16) they also record the `SET ROLE` role in `details.role`.
- The roles are NOLOGIN and the login user is still `postgres` with trust auth on localhost. Separate login users and passwords are a deployment step, outside this dev setup.

## Addendum (2026-10-27, migration 0005): `SET ROLE` is not a boundary for a superuser session
The query console (`omnievidence.console`) runs user-typed SQL. It first logged in as `postgres` and then ran `SET ROLE`. A probe on a throwaway database proved that typed SQL could undo this: in app mode, `DO $$ BEGIN RESET ROLE; CREATE TABLE … END $$` created a table as superuser. The fix is in the database, not in the client code: the console now logs in as `omnievidence_console` (LOGIN, NOINHERIT, no privileges of its own), which may `SET ROLE` only to the reader or app role. `RESET ROLE` now lands on a powerless role, and `SET ROLE postgres` is refused. Test: `test_typed_sql_cannot_escape_to_superuser`. The batch writers (`ingest`, `spatialrx`) still log in as `postgres` and `SET ROLE`: that is safe only because they run no user-supplied SQL.
