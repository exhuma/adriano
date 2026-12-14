"""
Shared helpers of the ingest runner tests.

The runner works on namespace ``test`` (registrations ``one``, pollable,
and ``pushonly``); ``remote`` belongs to namespace ``second``. Waits are
bounded by deadlines, never fixed sleeps.
"""

import threading
from collections.abc import Callable
from typing import Any

from app.services.ingest_runner import IngestRunner
from app.services.runner_status import STALE_AFTER
from app.storage.port import (
    PollJob,
    PollJobRequest,
    PollTrigger,
    RunnerRecord,
)
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING

#: Upper bound for waiting on another thread; never a fixed sleep.
DEADLINE_SECONDS = 30

#: A wait long enough that only a NOTIFY can end it within the deadline.
AN_HOUR = 3600.0

#: Namespaces ``test`` and ``second`` and their registrations.
CATALOG = """
namespaces: [{id: test, title: Test}, {id: second, title: Second}]
sources:
  - {id: one, namespace: test, type: fake, world: w, published_ref: main}
  - id: pushonly
    namespace: test
    type: fake
    world: empty
    published_ref: main
    intake: [push]
  - {id: remote, namespace: second, type: fake, world: empty,
     published_ref: main}
"""


class FakeClock:
    """A monotonic clock that moves only when told."""

    def __init__(self) -> None:
        """Start at an arbitrary time."""
        self.now = 1000.0

    def __call__(self) -> float:
        """
        Read the time.

        :returns: Seconds.
        """
        return self.now

    def advance(self, seconds: float) -> None:
        """
        Move the clock forward.

        :param seconds: How far.
        """
        self.now += seconds


class WaitSpy:
    """
    A lease that tells when the runner really waits for a NOTIFY.

    :param lease: The real lease.
    """

    def __init__(self, lease: RunnerLease) -> None:
        """
        Wrap the lease.

        :param lease: The real lease.
        """
        self.lease = lease
        self.idle = threading.Event()

    def try_acquire(self) -> bool:
        """
        Take the lease; see :meth:`RunnerLease.try_acquire`.

        :returns: Whether it is held.
        """
        return self.lease.try_acquire()

    def listen(self) -> None:
        """See :meth:`RunnerLease.listen`."""
        self.lease.listen()

    def wait(self, seconds: float) -> bool:
        """
        Wait; note when a wait found nothing.

        :param seconds: Longest wait.
        :returns: Whether a NOTIFY arrived.
        """
        woken = self.lease.wait(seconds)
        if not woken:
            self.idle.set()
        return woken

    def check(self) -> None:
        """See :meth:`RunnerLease.check`."""
        self.lease.check()

    def release(self) -> None:
        """See :meth:`RunnerLease.release`."""
        self.lease.release()


#: Builds a runner of namespace ``test``; see the ``build`` fixture.
type Build = Callable[..., IngestRunner]


def jobs(provider: PostgresStoreProvider) -> list[PollJob]:
    """
    List every job, newest first per namespace.

    :param provider: Store provider.
    :returns: The jobs.
    """
    with provider.unit_of_work() as store:
        return store.list_poll_jobs(100, visibility=EVERYTHING)


def runner_rows(provider: PostgresStoreProvider) -> dict[str, RunnerRecord]:
    """
    Read the runner rows by namespace.

    :param provider: Store provider.
    :returns: The rows.
    """
    with provider.unit_of_work() as store:
        rows = store.list_runners(STALE_AFTER, visibility=EVERYTHING)
    return {row.namespace: row for row in rows}


def enqueue(
    provider: PostgresStoreProvider,
    source_id: str | None,
    namespace: str = "test",
) -> PollJob:
    """
    Request an ``api`` job.

    :param provider: Store provider.
    :param source_id: Registration, ``None`` for the whole namespace.
    :param namespace: Namespace id.
    :returns: The pending job.
    """
    with provider.unit_of_work() as store:
        return store.enqueue_poll_job(
            PollJobRequest(
                namespace=namespace,
                source_id=source_id,
                trigger=PollTrigger.API,
            )
        )


def started(build: Build, **changes: Any) -> IngestRunner:
    """
    Build and start a runner, and run its startup job.

    :param build: Runner factory.
    :param changes: Overrides for the factory.
    :returns: The runner, idle.
    """
    runner = build(**changes)
    assert runner.start() is True
    startup = runner.step(0)
    assert startup is not None and startup.trigger is PollTrigger.SCHEDULE
    return runner
