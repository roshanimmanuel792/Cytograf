"""W10: N sessions register the same content at once; exactly one version may result, with no unhandled error."""
import threading

import psycopg
import pytest

from conftest import fresh_database, migrate, query

FALLBACK = ("SELECT dataset_version_id, false FROM dataset_versions "
            "WHERE dataset_id = %(dataset_id)s AND content_checksum = %(content_checksum)s")


def register(conn, params):
    """Q1, then the fallback as a NEW statement if Q1's snapshot predates a concurrent commit (0 rows)."""
    row = conn.execute(query("q01_register_version"), params).fetchone()
    if row is None:
        return conn.execute(FALLBACK, params).fetchone(), True
    return row, False


@pytest.mark.parametrize("n_sessions", [2, 8])
def test_concurrent_duplicate_registration(db_url, n_sessions):
    checksum = f"{n_sessions:064x}"
    with psycopg.connect(db_url, autocommit=True) as setup:  # committed, in its own dataset: other tests are unaffected
        dataset_id = setup.execute(
            "INSERT INTO datasets (source_id, accession, title) VALUES (1, %s, 'SYNTHETIC concurrency test') "
            "RETURNING dataset_id", [f"CONCURRENCY-{n_sessions}"]).fetchone()[0]

    barrier = threading.Barrier(n_sessions)
    results, errors = [], []

    def worker(i):
        try:
            with psycopg.connect(db_url) as c:
                barrier.wait()
                results.append(register(c, {"dataset_id": dataset_id, "version_label": f"w{i}",
                                            "content_checksum": checksum}))
                c.commit()
        except Exception as e:  # surfaced by the assertion below
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_sessions)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    ids = {row[0] for row, _ in results}
    assert len(results) == n_sessions and len(ids) == 1
    assert sum(row[1] for row, _ in results) == 1  # exactly one session created it
    with psycopg.connect(db_url) as c:
        assert c.execute("SELECT count(*) FROM dataset_versions WHERE dataset_id = %s", [dataset_id]).fetchone() == (1,)
    # How many sessions hit the zero-row snapshot case is timing-dependent; it is reported, not asserted.
    print(f"{n_sessions} sessions: {sum(retried for _, retried in results)} needed the fallback statement")


CLAIM = ("UPDATE import_jobs SET status = 'running', started_at = now() "
         "WHERE import_job_id = %s AND status = 'pending' RETURNING 1")  # the T2 statement from ingest.register


@pytest.mark.parametrize("n_sessions", [2, 8])
def test_concurrent_job_claim_has_exactly_one_winner(n_sessions):
    """T2: N workers race to claim one pending job; exactly one UPDATE matches, the rest see no row and stop.
    Own database: the job rows are committed, and the shared test DB has tests that count import jobs and audit rows."""
    db_url = fresh_database(f"omnievidence_claim_{n_sessions}")
    migrate(db_url)
    with psycopg.connect(db_url, autocommit=True) as setup:  # committed, so every worker sees the pending row
        setup.execute("INSERT INTO data_sources (name, base_url) VALUES ('claim', 'https://example.org')")
        setup.execute("INSERT INTO datasets (source_id, accession, title) VALUES (1, 'CLAIM', 'SYNTHETIC claim test')")
        job_id = setup.execute("INSERT INTO import_jobs (dataset_id, idempotency_key) VALUES (1, 'claim-race') "
                               "RETURNING import_job_id").fetchone()[0]

    barrier = threading.Barrier(n_sessions)
    winners, errors = [], []

    def worker():
        try:
            with psycopg.connect(db_url) as c:
                barrier.wait()
                if c.execute(CLAIM, [job_id]).fetchone() is not None:
                    winners.append(1)
                c.commit()
        except Exception as e:  # surfaced by the assertion below
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(n_sessions)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len(winners) == 1
    with psycopg.connect(db_url) as c:
        assert c.execute("SELECT status FROM import_jobs WHERE import_job_id = %s", [job_id]).fetchone() == ("running",)
        # the claim is audited exactly once, by the status trigger
        assert c.execute("SELECT count(*) FROM audit_events WHERE entity_table = 'import_jobs' AND entity_id = %s "
                         "AND action = 'status:running'", [job_id]).fetchone() == (1,)
