"""Logical backup and verified restore (M9).

dump:    pg_dump --format=custom (compressed, restorable selectively, includes GRANTs; roles are cluster-wide and not dumped).
restore: pg_restore into a NEW empty database only, never over an existing one, in a single transaction (all or nothing).
verify:  per-table row count + md5 of every row's text form, compared between source and restored database.

Usage:
  uv run python -m omnievidence.backup dump backups/omnievidence.dump
  uv run python -m omnievidence.backup restore backups/omnievidence.dump omnievidence_restore   # fresh DB, then verify
"""
import subprocess
import sys
from pathlib import Path

import psycopg

from omnievidence.db import DATABASE_URL, PG_BIN, fresh_database

TABLES = """SELECT format('%I.%I', schemaname, tablename) FROM pg_tables
            WHERE schemaname = 'public' ORDER BY tablename"""


def dump(url: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([PG_BIN / "pg_dump", "--format=custom", "--file", path, "--dbname", url], check=True)


def restore(path: Path, url: str) -> None:
    subprocess.run([PG_BIN / "pg_restore", "--single-transaction", "--exit-on-error", "--dbname", url, path], check=True)


def fingerprint(url: str) -> dict[str, tuple[int, str | None]]:
    """{table: (row count, md5 of all rows in a fixed order)}; any lost, extra or changed row changes it."""
    with psycopg.connect(url) as c:
        return {t: c.execute(f"SELECT count(*), md5(string_agg(x::text, E'\n' ORDER BY x::text)) FROM {t} x").fetchone()
                for (t,) in c.execute(TABLES).fetchall()}


def main(argv: list[str]) -> None:
    if argv[:1] == ["dump"] and len(argv) == 2:
        dump(DATABASE_URL, Path(argv[1]))
    elif argv[:1] == ["restore"] and len(argv) == 3:
        if argv[2] in ("postgres", DATABASE_URL.rsplit("/", 1)[-1]):  # fresh_database drops its target
            sys.exit("refusing to restore over the live database")
        target = fresh_database(argv[2])
        restore(Path(argv[1]), target)
        src, dst = fingerprint(DATABASE_URL), fingerprint(target)
        bad = sorted(t for t in src.keys() | dst.keys() if src.get(t) != dst.get(t))
        print(f"{len(dst)} tables restored; {'MISMATCH: ' + ', '.join(bad) if bad else 'all fingerprints match the live database'}")
        sys.exit(1 if bad else 0)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
