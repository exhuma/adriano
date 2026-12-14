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
from app.storage.port import (
    PollJob,
    PollTrigger,
)
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING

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
