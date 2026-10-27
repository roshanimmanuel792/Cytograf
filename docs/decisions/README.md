# Architecture Decision Records

D1–D12 were decided and approved together on 2026-10-21. Their context, alternatives and consequences are in one table, [design-review.md §3](../design-review.md#3-major-decisions-and-alternatives). They are not copied here, so there is one source of truth. Later decisions each get their own file.

| ID | Decision | Status | Date |
|---|---|---|---|
| D1 | Labels attach to subjects, scoped to a dataset version | Accepted | 2026-10-21 |
| D2 | Composite FKs carry `dataset_version_id` through derived tables | Accepted | 2026-10-21 |
| D3 | Leakage constraints (one partition per subject per fold; tested once) in the schema | Accepted | 2026-10-21 |
| D4 | Lifecycle enforced by a shared trigger plus per-state CHECKs | Accepted | 2026-10-21 |
| D5 | Idempotency by natural key + `ON CONFLICT`; retries as new job rows | Accepted; measured by B5 ([D15](0015-keep-on-conflict-registration.md)) | 2026-10-21 |
| D6 | Audit by `SECURITY DEFINER` trigger; app cannot write audit rows | Accepted; extended by [D16](0016-audit-inserts.md) | 2026-10-21 |
| D7 | Metric definitions separate; metric identity unique with NULLS NOT DISTINCT | Accepted | 2026-10-21 |
| D8 | An evaluation run references exactly one feature set | Accepted | 2026-10-21 |
| D9 | Out of v1: spots/slides tables, GIN indexes, materialized views | Accepted | 2026-10-21 |
| D10 | Indexes only through benchmarks (adopted in migration 0003) | Accepted | 2026-10-21 |
| D11 | Alembic with hand-written SQL, psycopg 3 | Accepted | 2026-10-21 |
| D12 | Separate registry, test and benchmark databases | Accepted | 2026-10-21 |
| [D13](0013-least-privilege-roles.md) | Reader role; column-level lifecycle UPDATE; writers run as the app role; one pipeline version per code revision | Accepted | 2026-10-27 |
| [D14](0014-logical-backup-and-verified-restore.md) | Logical backup with `pg_dump -Fc` plus a roles file; restore only into a new database, verified by per-table fingerprints; drilled on a fresh cluster | Accepted | 2026-10-27 |
| [D15](0015-keep-on-conflict-registration.md) | Keep `INSERT … ON CONFLICT` registration (B5) | Accepted | 2026-10-27 |
| [D16](0016-audit-inserts.md) | Statement-level audit of every insert into registry/provenance tables; effective role on every audit row | Accepted | 2026-10-27 |
| [D17](0017-read-only-http-api.md) | Read-only FastAPI over the named queries, with its own read-only login role | Accepted | 2026-10-27 |
