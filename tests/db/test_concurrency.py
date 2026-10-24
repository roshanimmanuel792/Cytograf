"""W10: N sessions register the same content at once; exactly one version may result, with no unhandled error."""
import threading

import psycopg
import pytest

from conftest import query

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
