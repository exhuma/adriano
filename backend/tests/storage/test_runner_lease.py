"""
Tests for the runner lease: exclusivity, release, NOTIFY and loss.

Concurrency is checked against deadlines, never fixed sleeps.
"""

import hashlib
import threading
import time
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text

from app.errors import LeaseLostError
from app.storage.port import PollJobRequest, PollTrigger
from app.storage.postgres.runner_lease import RunnerLease, lease_key
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import database_url_for_tests

#: Upper bound for waiting on another session; never a fixed sleep.
DEADLINE_SECONDS = 30

#: A wait long enough that only a NOTIFY can end it within the deadline.
AN_HOUR = 3600.0


def lease(namespace: str = "test") -> RunnerLease:
    """
    Prepare a lease on the test database.

    :param namespace: The namespace.
    :returns: The lease, not yet entered.
    """
    return RunnerLease(database_url_for_tests(), namespace)


@pytest.fixture
def held(engine: Engine) -> Iterator[RunnerLease]:
    """
    Hold the lease of namespace ``test``, listening.

    :param engine: Clean engine (ensures the schema exists).
    :returns: The entered, held lease.
    """
    with lease() as current:
        assert current.try_acquire()
        current.listen()
        yield current


def test_lease_key_is_the_signed_sha256_prefix() -> None:
    """Ensure the key is the first 8 bytes of the namespaced SHA-256."""
    digest = hashlib.sha256(b"adriano-runner\x00platform").digest()

    key = lease_key("platform")

    assert key == int.from_bytes(digest[:8], "big", signed=True)
    assert -(2**63) <= key < 2**63
    assert lease_key("payments") != key


def test_a_second_lease_of_a_namespace_is_refused(
    held: RunnerLease,
) -> None:
    """Ensure one holder per namespace; other namespaces are free."""
    with lease("test") as same, lease("second") as other:
        assert same.try_acquire() is False
        assert other.try_acquire() is True


def test_leaving_the_block_releases_the_lease(engine: Engine) -> None:
    """Ensure closing the lease connection frees the namespace."""
    with lease() as first:
        assert first.try_acquire()

    with lease() as second:
        assert second.try_acquire() is True


def test_release_frees_the_lease_on_an_open_connection(
    held: RunnerLease,
) -> None:
    """Ensure an explicit release lets the next runner in."""
    held.release()

    with lease() as next_runner:
        assert next_runner.try_acquire() is True


def test_wait_wakes_on_a_notify_of_its_namespace(
    held: RunnerLease, provider: PostgresStoreProvider
) -> None:
    """Ensure an enqueue wakes an hour-long wait within the deadline."""
    woken: list[bool] = []
    waiter = threading.Thread(target=lambda: woken.append(held.wait(AN_HOUR)))
    waiter.start()

    with provider.unit_of_work() as store:
        store.enqueue_poll_job(
            PollJobRequest(
                namespace="test", source_id=None, trigger=PollTrigger.API
            )
        )
    waiter.join(DEADLINE_SECONDS)

    assert not waiter.is_alive()
    assert woken == [True]


def test_wait_goes_on_past_another_namespace(
    held: RunnerLease, provider: PostgresStoreProvider
) -> None:
    """Ensure a NOTIFY of another namespace does not end the wait."""
    woken: list[bool] = []
    waiter = threading.Thread(target=lambda: woken.append(held.wait(AN_HOUR)))
    waiter.start()

    for namespace in ("second", "test"):
        with provider.unit_of_work() as store:
            store.enqueue_poll_job(
                PollJobRequest(
                    namespace=namespace,
                    source_id=None,
                    trigger=PollTrigger.API,
                )
            )
    waiter.join(DEADLINE_SECONDS)

    assert not waiter.is_alive()
    assert woken == [True]


def test_wait_without_a_notify_returns_false(held: RunnerLease) -> None:
    """Ensure a zero wait only looks and finds nothing."""
    assert held.wait(0) is False


def terminate(engine: Engine, current: RunnerLease) -> None:
    """
    Kill the database session holding a lease and wait until it is gone.

    :param engine: Engine on the test database.
    :param current: The held lease.
    """
    high, low = divmod(current.key % (1 << 64), 1 << 32)
    with engine.begin() as connection:
        pid = connection.execute(
            text(
                "SELECT pid FROM pg_locks WHERE locktype = 'advisory' "
                "AND granted AND classid = :high AND objid = :low "
                "AND objsubid = 1"
            ),
            {"high": high, "low": low},
        ).scalar_one()
        connection.execute(
            text("SELECT pg_terminate_backend(:pid)"), {"pid": pid}
        )
    deadline = time.monotonic() + DEADLINE_SECONDS
    while _alive(engine, pid):
        assert time.monotonic() < deadline, "the session never ended"
        time.sleep(0.05)


def _alive(engine: Engine, pid: int) -> bool:
    """
    Tell whether a database session still exists.

    :param engine: Engine on the test database.
    :param pid: Its backend process id.
    :returns: Whether it is listed in ``pg_stat_activity``.
    """
    with engine.connect() as connection:
        found = connection.execute(
            text("SELECT count(*) FROM pg_stat_activity WHERE pid = :pid"),
            {"pid": pid},
        ).scalar_one()
    return found > 0


def test_check_and_wait_fail_when_the_connection_is_lost(
    engine: Engine, held: RunnerLease
) -> None:
    """Ensure a dropped lease connection is reported, not ignored."""
    terminate(engine, held)

    with pytest.raises(LeaseLostError):
        held.wait(AN_HOUR)
    with pytest.raises(LeaseLostError):
        held.check()


def test_check_fails_without_the_lease(engine: Engine) -> None:
    """Ensure a lease that was never taken does not pass the check."""
    with lease() as current, pytest.raises(LeaseLostError):
        current.check()
