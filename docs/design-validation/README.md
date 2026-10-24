# Design validation (not migrations)

Evidence for `docs/design-review.md`. It runs the proposed DDL sketch, a fixture, the catalogue queries and constraint-violation tests on a **throwaway** PostgreSQL 18 cluster. The cluster is created in a temp directory on port 55432 and deleted on exit.

```bash
bash docs/design-validation/run.sh > run_output.txt 2>&1   # needs PostgreSQL 18 binaries in C:\Program Files\PostgreSQL\18\bin
```

| File | Content |
|---|---|
| `01_ddl.sql` | schema sketch: 27 tables, 3 partial unique indexes, 6 triggers, app role |
| `02_fixtures.sql` | real GSE301720 metadata and 25 real file checksums, plus **SYNTHETIC** provenance/metric rows (placeholder values, not results) |
| `03_queries.sql` | catalogue queries Q1–Q13 as `PREPARE`d statements |
| `04_negative.sql` | 22 expected-failure checks, a rollback check, least-privilege checks |
| `05_fk_index_coverage.sql` | which FKs lack a matching index |
| `run_output.txt` | output of the run on 2026-10-21 (22/22 PASS, 0 errors) |

These files are superseded by `db/migrations/` and `db/queries/` once Slice A is implemented. Do not apply them to a real database.
