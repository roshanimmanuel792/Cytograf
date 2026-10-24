#!/usr/bin/env bash
# Project-local PostgreSQL 18 cluster in .pgdata/ (Git-ignored): port 55433, localhost only, trust auth.
# Independent of the postgresql-x64-18 Windows service. Usage: db/cluster.sh init|start|stop|status
set -euo pipefail
BIN="${PG_BIN:-/c/Program Files/PostgreSQL/18/bin}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PGDATA="$ROOT/.pgdata"
PORT=55433
case "${1:-}" in
  init)
    [ -e "$PGDATA" ] && { echo "$PGDATA already exists; not touching it"; exit 1; }
    "$BIN/initdb.exe" -D "$PGDATA" -U postgres -A trust -E UTF8 --locale=C >/dev/null
    "$0" start
    "$BIN/createdb.exe" -h localhost -p $PORT -U postgres omnievidence
    echo "created database omnievidence on localhost:$PORT" ;;
  start)  "$BIN/pg_ctl.exe" -D "$PGDATA" -o "-p $PORT -c listen_addresses=localhost -c timezone=UTC" -l "$PGDATA/server.log" -w start >/dev/null 2>&1 && echo "running on localhost:$PORT" ;;  # redirect: the server inherits stdout and would hold pipes open
  stop)   "$BIN/pg_ctl.exe" -D "$PGDATA" -m fast -w stop ;;
  status) "$BIN/pg_ctl.exe" -D "$PGDATA" status ;;
  *) echo "usage: $0 init|start|stop|status"; exit 2 ;;
esac
