# D15. Keep `INSERT … ON CONFLICT` for concurrent registration

- **Status:** accepted, 2026-10-27, from benchmark B5 ([report](../../benchmarks/reports/2026-10-27-b5-concurrency.md)).

## Context
D5 chose `ON CONFLICT` for idempotent registration, but no timed concurrency measurement existed. B5 compared it with a naive SELECT-then-INSERT at 2–16 colliding sessions (1,000 rounds each).

## Decision
Keep Q1 (`ON CONFLICT DO NOTHING` plus a fallback SELECT when the statement's snapshot is too old).

## Consequences
- Both variants were always correct, because the UNIQUE constraint arbitrates. The naive variant turned up to 91% of registrations into `unique_violation` errors (14,530 of 16,000 at 16 sessions); ON CONFLICT produced none.
- Latency was faster only at 8 sessions (median 7.47 → 5.18 ms, IQRs disjoint) and neutral at 2, 4 and 16. Speed is not the reason for the decision.
- The fallback SELECT stays necessary: 61% of registrations at 16 sessions used it.
- `ON CONFLICT DO UPDATE … RETURNING` would remove the fallback, but it writes on every duplicate and needs UPDATE privilege, which D13 withholds. Not adopted.
