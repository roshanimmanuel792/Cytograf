# D17. Read-only HTTP API over the named queries

- **Status:** accepted, 2026-10-27. Implemented in `src/omnievidence/api.py` and migration `0007_api_login_role`.

## Context
M8 asks for dataset, import, lineage, metrics and benchmark endpoints. The site is static and never queries the database. The console runs ad-hoc SQL for exploration. Nothing served the registry to other programs.

## Decision
- FastAPI (the stack the project already declared). 16 GET endpoints, each running exactly one file from `db/queries/` with typed, validated parameters: ids `>= 1`, bounded strings, and a regex for the audit table name. There is no write endpoint and no SQL input.
- **Its own login role, `omnievidence_api`:** it inherits only `omnievidence_reader`, cannot `SET ROLE` (`SET FALSE`), and is `default_transaction_read_only`. Unlike the console (D13 addendum), the API has no `SET ROLE` step, so there is nothing to escape from. Even a session that turns read-only off has no INSERT privilege (tested).
- Single-entity lookups return 404 when the query finds nothing; collections return `[]`. Q8 (`/health-check`) uses the server's current time as `as_of`; tests call the query with fixed times instead.
- One connection per request, no pool. This is marked as a shortcut in the code; a pool would only be justified by a measured request rate.

## Alternatives
- **SQLAlchemy ORM models:** they would duplicate 17 hand-written, tested queries as a second source of truth.
- **PostgREST:** an extra service, and it exposes tables rather than the documented workload queries.
- **Reuse the console login:** it can become the app role, so it is too strong for a read API.

## Consequences
- `uv run uvicorn omnievidence.api:app` serves on 127.0.0.1:8000, with OpenAPI docs at `/docs`.
- Tests (`tests/integration/test_api.py`, 11): values match the fixtures and SQL; 404/422 at the boundary; every endpoint answers without a 5xx; the API login cannot write.
- Found while testing on real data: Q8 reports the SpatialRx `predictions` artifact as "never used", because it is an output, and outputs feed no feature set. This is a known false positive of Q8's definition, recorded rather than silently changed.
