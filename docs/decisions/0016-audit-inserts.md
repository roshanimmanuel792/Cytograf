# D16. Audit every insert into registry and provenance tables

- **Status:** accepted, 2026-10-27. Implemented in migration `0006_audit_inserts`; extends D6.

## Context
D6 audited only status changes of jobs and runs. Who registered a dataset version, a label, a feature set or a metric, and when, was not recorded. That gap mattered once the live query console allowed interactive inserts through the app role. Separately, `actor` (`session_user`) is the login user, so a writer that ran `SET ROLE omnievidence_app` was recorded as `postgres`.

## Decision
- One `SECURITY DEFINER` **statement-level** `AFTER INSERT` trigger (`audit_insert()`, transition table `new_rows`) on 19 tables: the registry, scientific-metadata and provenance tables. It writes one audit row per INSERT statement, with the row count and the first and last id of a single-column bigint PK. `entity_id` is set for a single-row insert and NULL for a batch.
- Statements that insert nothing (`ON CONFLICT DO NOTHING` on an idempotent re-run) write nothing.
- Every audit row also records `current_setting('role')`, the `SET ROLE` role. Inside a `SECURITY DEFINER` function `current_user` is the owner, so it cannot be used for this.
- Not audited: the jobs/runs tables (their INSERT is already the `status:pending` event) and the benchmark tables (SYNTHETIC measurements, not provenance).

## Alternatives
- **Row-level insert triggers:** exact per-row trail, but a 10⁶-metric bulk load would write 10⁶ audit rows.
- **`pgaudit` extension:** not installed. It logs to the server log rather than to a queryable table.
- **Logical decoding / CDC:** infrastructure without a use case here (CLAUDE.md).

## Consequences
- `audit_events.entity_id` became nullable, guarded by `CHECK (entity_id IS NOT NULL OR action = 'insert')`.
- A batch row says how many rows and which id range were inserted, but not their values. The rows themselves are immutable for the app role (no UPDATE/DELETE), so the id range identifies them.
- The cost is one transition-table scan per INSERT statement. B1–B5 were measured before 0006; the B3/B4 write-cost tables (`import_jobs`, `evaluation_runs`) are not among the new triggers.
- Test: `test_inserts_are_audited_with_login_and_effective_role` in `tests/db/test_constraints.py`.
