"""
Tests for starting and stopping the ingest runner.

Schema wait, standby, recovery of a lost runner's jobs, the runner row,
the startup job, the stop event and a lost lease.
"""

import logging
import threading

import pytest
from sqlalchemy import Engine

from app.domain.frontmatter import JsonValue
from app.errors import LeaseLostError
from app.services.polling import PollingService, PollOutcome
from app.services.registrations import IngestScope
from app.storage.port import (
    PollJob,
    PollJobState,
    PollTrigger,
    RegistrationConfig,
    RunnerActivity,
)
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import (
    AN_HOUR,
    Build,
    WaitSpy,
    enqueue,
    jobs,
    runner_rows,
    started,
)
from tests.storage.conftest import database_url_for_tests
from tests.storage.test_runner_lease import terminate


def test_start_waits_for_the_schema_head(build: Build) -> None:
    """Ensure the runner checks the schema until it is at head."""
    answers = iter([False, False, True])
    calls: list[bool] = []

    def ready() -> bool:
        calls.append(True)
        return next(answers)

    runner = build(schema_ready=ready)

    assert runner.start() is True
    assert len(calls) == 3


def test_stop_while_waiting_for_the_schema_starts_nothing(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure the stop event ends the schema wait; nothing is touched."""
    stop = threading.Event()

    def never_ready() -> bool:
        stop.set()
        return False

    build(schema_ready=never_ready).run(stop)

    assert (runner_rows(provider), jobs(provider)) == ({}, [])
    with RunnerLease(database_url_for_tests(), "test") as lease:
        assert lease.try_acquire() is True


def test_standby_waits_until_the_lease_is_free(build: Build) -> None:
    """Ensure a second runner of the namespace waits for the lease."""
    leader = build()
    assert leader.start()
    attempts: list[bool] = []
    with RunnerLease(database_url_for_tests(), "test") as lease:

        class Standby(WaitSpy):
            def try_acquire(self) -> bool:
                acquired = super().try_acquire()
                attempts.append(acquired)
                if not acquired and len(attempts) == 2:
                    leader.close()
                return acquired

        standby = build(lease=Standby(lease), instance_id="standby")

        assert standby.start() is True
    assert attempts == [False, False, True]


def seed_running(provider: PostgresStoreProvider, namespace: str) -> PollJob:
    """
    Leave a running job of a lost runner.

    :param provider: Store provider.
    :param namespace: Its namespace.
    :returns: The running job.
    """
    pending = enqueue(provider, None, namespace)
    with provider.unit_of_work() as store:
        job = store.claim_poll_job(pending.id, "lost-runner")
    assert job is not None
    return job


def test_start_fails_running_jobs_of_its_namespace_only(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure recovery marks the lost jobs, not another namespace's."""
    mine = seed_running(provider, "test")
    theirs = seed_running(provider, "second")

    build().start()

    states = {job.id: job for job in jobs(provider)}
    assert states[mine.id].state is PollJobState.FAILED
    error = states[mine.id].error
    assert error is not None and error.code == "runner_lost"
    assert states[theirs.id].state is PollJobState.RUNNING


def test_start_records_the_runner_and_requests_a_startup_poll(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure a started runner is alive and has a scheduled job pending."""
    build().start()

    row = runner_rows(provider)["test"]
    (job,) = jobs(provider)
    assert (row.instance_id, row.alive, row.activity) == (
        "runner-test",
        True,
        RunnerActivity.IDLE,
    )
    assert row.poll_interval_minutes == 15
    assert (job.state, job.trigger, job.source_id) == (
        PollJobState.PENDING,
        PollTrigger.SCHEDULE,
        None,
    )


def test_start_logs_what_the_sync_froze(
    build: Build,
    provider: PostgresStoreProvider,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Ensure a registration stored in another namespace is reported."""
    with provider.unit_of_work() as store:
        store.sync_registrations(
            "second",
            [
                RegistrationConfig(
                    id="one", namespace="second", type="fake", config={}
                )
            ],
        )
    runner = build()

    with caplog.at_level(logging.WARNING):
        runner.start()
    startup = runner.step(0)

    assert "sources[0] (one): disabled: namespace changed from second " in (
        caplog.text
    )
    assert startup is not None and startup.outcome == ()


class StoppingService(PollingService):
    """A polling service that asks the runner to stop mid-poll."""

    def __init__(
        self,
        provider: PostgresStoreProvider,
        scope: IngestScope,
        stop: threading.Event,
    ) -> None:
        """
        Store the stop event.

        :param provider: Store provider.
        :param scope: The namespace's registrations.
        :param stop: The runner's stop event.
        """
        super().__init__(provider, scope)
        self.stop = stop

    async def poll_all(self, *, trigger: JsonValue = None) -> list[PollOutcome]:
        """
        Set the stop event, then poll.

        :param trigger: Who triggered the poll.
        :returns: The outcomes.
        """
        self.stop.set()
        return await super().poll_all(trigger=trigger)


def test_stop_event_lets_the_job_finish_and_stops_the_runner(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure a stop mid-job finishes it, records the stop, frees the lease."""
    stop = threading.Event()
    runner = build(polling=lambda scope: StoppingService(provider, scope, stop))

    runner.run(stop)

    (job,) = jobs(provider)
    row = runner_rows(provider)["test"]
    assert (job.state, [o.source_id for o in job.outcome]) == (
        PollJobState.DONE,
        ["one"],
    )
    assert row.stopped_at is not None
    assert (row.activity, row.alive) == (RunnerActivity.STOPPED, False)
    with RunnerLease(database_url_for_tests(), "test") as lease:
        assert lease.try_acquire() is True


def test_lost_lease_stops_the_step(build: Build, engine: Engine) -> None:
    """Ensure a dropped lease connection is raised, not ignored."""
    with RunnerLease(database_url_for_tests(), "test") as lease:
        runner = started(build, lease=lease)
        terminate(engine, lease)

        with pytest.raises(LeaseLostError):
            runner.step(AN_HOUR)
        runner.close()
