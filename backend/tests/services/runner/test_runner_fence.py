"""
Tests for the fence of a job's writes.

A runner whose job a new leader recovered (failed as ``runner_lost``)
between collecting and applying writes nothing of it, and the step
raises :class:`~app.errors.LeaseLostError`; so does a job whose lease
check fails before the apply.
"""

import functools
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace

import pytest
from sqlalchemy import Engine, text

from app.catalog_config import CatalogConfig
from app.errors import LeaseLostError
from app.runner_composition import job_context
from app.services.ingest_jobs import poll_once
from app.services.ingest_runner import RUNNER_LOST
from app.storage.port import CatalogStore, JobError, PollJobState
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import Build, jobs

LOST = JobError(RUNNER_LOST, "the runner stopped while running the job")


class TakeoverProvider:
    """
    A store provider that lets a new leader recover before the apply.

    The first :meth:`lock_registration` (the first apply, after the
    whole collection) runs *takeover* in a unit of work of its own.

    :param provider: The real provider.
    :param takeover: What the new leader does.
    """

    def __init__(
        self,
        provider: PostgresStoreProvider,
        takeover: Callable[[CatalogStore], object],
    ) -> None:
        """
        Wrap the provider.

        :param provider: The real provider.
        :param takeover: What the new leader does.
        """
        self.provider = provider
        self.takeover = takeover
        self.taken_over = False

    def unit_of_work(self) -> AbstractContextManager[CatalogStore]:
        """
        Open a unit of work of the real provider.

        :returns: The unit of work.
        """
        return self.provider.unit_of_work()

    @contextmanager
    def lock_registration(self, source_id: str) -> Iterator[CatalogStore]:
        """
        Take over once, then lock the registration.

        :param source_id: Registration id.
        :returns: The locked unit of work.
        """
        if not self.taken_over:
            self.taken_over = True
            with self.provider.unit_of_work() as store:
                self.takeover(store)
        with self.provider.lock_registration(source_id) as store:
            yield store


def records(engine: Engine) -> int:
    """
    Count the stored records.

    :param engine: Migrated engine.
    :returns: How many rows ``record`` has.
    """
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM record")).one()[0]


def test_recovered_job_writes_nothing_after_the_collection(
    build: Build,
    provider: PostgresStoreProvider,
    config: CatalogConfig,
    engine: Engine,
) -> None:
    """Ensure a takeover between collect and apply fences every write."""
    takeover = TakeoverProvider(
        provider, lambda store: store.fail_running_poll_jobs("test", LOST)
    )
    runner = build(context=functools.partial(job_context, takeover, config))
    runner.start()

    with pytest.raises(LeaseLostError):
        runner.step(0)

    (job,) = jobs(provider)
    assert takeover.taken_over is True
    assert job.state is PollJobState.FAILED
    assert job.error == LOST
    assert records(engine) == 0


def test_job_claimed_by_another_runner_writes_nothing(
    build: Build,
    provider: PostgresStoreProvider,
    config: CatalogConfig,
    engine: Engine,
) -> None:
    """Ensure the fence checks who claimed the job, not only its state."""

    def reclaim(store: CatalogStore) -> None:
        with engine.begin() as connection:
            connection.execute(text("UPDATE poll_job SET runner_id = 'other'"))

    takeover = TakeoverProvider(provider, reclaim)
    runner = build(context=functools.partial(job_context, takeover, config))
    runner.start()

    with pytest.raises(LeaseLostError):
        runner.step(0)

    (job,) = jobs(provider)
    assert (job.state, job.runner_id) == (PollJobState.RUNNING, "other")
    assert records(engine) == 0


def test_lost_lease_before_the_apply_writes_nothing(
    provider: PostgresStoreProvider, config: CatalogConfig, engine: Engine
) -> None:
    """Ensure the lease is checked before each write of a job."""

    def lost() -> None:
        raise LeaseLostError("lost the runner lease of namespace 'test'")

    context = replace(
        job_context(provider, config, "test", "cli-test"), check_lease=lost
    )

    with pytest.raises(LeaseLostError):
        poll_once(context, "one")

    (job,) = jobs(provider)
    assert job.state is PollJobState.RUNNING
    assert records(engine) == 0
