#!/usr/bin/env bash
# Throwaway PG18 cluster in a temp dir (port 55432, trust auth, localhost only), deleted on exit. Never touches the postgresql-x64-18 service.
set -euo pipefail
BIN="/c/Program Files/PostgreSQL/18/bin"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"   # cluster lives outside the repo
PGDATA="$WORK/pgdata"
export PGPORT=55432 PGHOST=localhost PGUSER=postgres
"$BIN/initdb.exe" -D "$PGDATA" -U postgres -A trust -E UTF8 --locale=C >/dev/null
"$BIN/pg_ctl.exe" -D "$PGDATA" -o "-p 55432 -c listen_addresses=localhost" -l "$WORK/pg.log" -w start >/dev/null
trap '"$BIN/pg_ctl.exe" -D "$PGDATA" -m fast -w stop >/dev/null; rm -rf "$WORK"' EXIT
"$BIN/psql.exe" -X -q -d postgres -c "SELECT version();" -At
"$BIN/createdb.exe" design
for f in 01_ddl.sql 02_fixtures.sql 03_queries.sql 04_negative.sql 05_fk_index_coverage.sql; do
  echo "########## $f"
  "$BIN/psql.exe" -X -q -d design -f "$HERE/$f"
done
