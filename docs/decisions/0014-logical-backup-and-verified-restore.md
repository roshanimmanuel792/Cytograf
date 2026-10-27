# D14. Logical backup and verified restore

- **Status:** accepted, 2026-10-27. Implemented in `src/omnievidence/backup.py`; tested in `tests/db/test_backup.py`.

## Context
M9 requires a backup/restore procedure tested on a disposable database. The registry is small (the dump of the real GSE301720 registry, with 8,660 benchmark measurements, is about 120 KB). Large scientific arrays are files outside the database (H5AD), referenced by path and SHA-256.

## Decision
- `pg_dump --format=custom`: compressed, includes GRANTs, and can be restored selectively. Physical backups (`pg_basebackup`) and WAL archiving / PITR are not used: their benefit is recovery to a point in time for a busy server, which this single-user registry does not need.
- Restore only into a **new** database, never over an existing one (the CLI refuses the live database name), with `pg_restore --single-transaction --exit-on-error`, so a failed restore leaves nothing behind.
- Verification compares, for every table, the row count and the md5 of all rows' text forms in a fixed order. A lost, extra or changed row in any table fails it.

## Consequences
- Verified on the dev registry on 2026-10-27: 28 tables (27 + `alembic_version`), all fingerprints equal.
- The tests also check that a restored copy still enforces its rules (identity sequences, triggers, grants), and that Q18 reproducibility manifests are byte-identical after restore. This works because manifests use natural keys only.
- Roles are cluster-wide and not in the dump. A restore on a new cluster needs the roles first: running `uv run alembic upgrade head` on an empty database creates them.
- The backup covers the registry, not the H5AD/raw files. Those are re-verifiable from their SHA-256 values in `dataset_files` and `artifacts` (Q1b).

## Addendum (2026-10-27): restore drill on a brand-new cluster
The first drill, which restored a plain `pg_dump` onto a freshly `initdb`-ed cluster, **failed**: `pg_restore: error: ... role "omnievidence_reader" does not exist`. Roles are cluster-wide, so the dump's GRANTs referenced roles the new cluster did not have. The earlier tests had missed this because they restored within the same cluster.
- **Fix:** `dump` now also writes `<file>.roles.sql`, made by `pg_dumpall --roles-only --no-role-passwords` and filtered to `omnievidence_*`. Its `GRANTED BY <superuser>` clauses are stripped, so they work under any superuser name, and it contains no password hashes; passwords, if any are ever set, are re-set after a restore. `restore` applies it first and keeps any role that already exists.
- **Drill:** `db/restore_drill.sh` creates a throwaway cluster (port 55434, 0 project roles), dumps the live registry, restores it, compares all 28 table fingerprints with the live database, and checks that the API login cannot write and that the console cannot escape with `RESET ROLE`. The drill passed on 2026-10-27; the throwaway cluster is removed afterwards.
- CI cannot run the drill, because GitHub's PostgreSQL service has no `initdb`. CI tests the roles file instead (`test_dump_carries_project_roles_without_passwords`).
