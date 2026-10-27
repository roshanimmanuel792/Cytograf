#!/usr/bin/env bash
# Restore drill (D14): back up the dev registry, restore it onto a brand-new empty PostgreSQL cluster (no roles, no
# databases), verify every table's fingerprint against the live database, and check that the roles still behave.
# The throwaway cluster lives in a temp dir on port 55434 and is removed at the end. Usage: db/restore_drill.sh
set -euo pipefail
BIN="${PG_BIN:-/c/Program Files/PostgreSQL/18/bin}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
PORT=55434
NEW="postgresql://postgres@localhost:$PORT"
trap '"$BIN/pg_ctl.exe" -D "$TMP/data" -m fast -w stop >/dev/null 2>&1 || true; rm -rf "$TMP"' EXIT

"$BIN/initdb.exe" -D "$TMP/data" -U postgres -A trust -E UTF8 --locale=C >/dev/null
"$BIN/pg_ctl.exe" -D "$TMP/data" -o "-p $PORT -c listen_addresses=localhost -c timezone=UTC" -l "$TMP/log" -w start >/dev/null 2>&1  # redirect: see cluster.sh
echo "1. fresh cluster on :$PORT, roles: $("$BIN/psql.exe" -X -At -d "$NEW/postgres" -c "SELECT count(*) FROM pg_roles WHERE rolname LIKE 'omnievidence%'")"

cd "$ROOT"
uv run python -m omnievidence.backup dump "$TMP/registry.dump"
echo "2. dumped the live registry ($(wc -c < "$TMP/registry.dump") bytes + $(wc -l < "$TMP/registry.dump.roles.sql") role statements)"

# restore + per-table fingerprint comparison against the live database (exit 1 on any mismatch)
TEST_ADMIN_URL="$NEW/postgres" uv run python -m omnievidence.backup restore "$TMP/registry.dump" omnievidence_drill | sed 's/^/3. /'

# no user in the URI: a user there would override -U and silently run the role checks as postgres
q() { "$BIN/psql.exe" -X -At -h localhost -p $PORT -d omnievidence_drill "$@" 2>&1 | tr -d '\r'; }
refused() {
  local err
  err=$(grep -m1 -E "permission denied|read-only transaction" <<< "$2") && echo "$1 -> refused: $err" \
    || { echo "$1 -> NOT refused: $2"; exit 1; }
}
echo "4. schema revision $(q -U postgres -c 'SELECT version_num FROM alembic_version')"
refused "5. api login INSERT" "$(q -U omnievidence_api -c "INSERT INTO data_sources (name, base_url) VALUES ('drill', 'x')" || true)"
refused "6. console RESET ROLE escape" "$(q -U omnievidence_console -c "SET ROLE omnievidence_app" \
  -c "DO \$\$ BEGIN RESET ROLE; CREATE TABLE drill_escape (x int); END \$\$" || true)"
echo "drill passed"
