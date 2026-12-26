"""
Tests for the ingest runner's steps.

Running jobs, re-checking claims, waking on NOTIFY, the schedule and
pruning, driven with ``step()`` and a fake clock. The NOTIFY test waits
an hour unless the notification wakes the runner.
"""

import datetime
import threading
import uuid

from sqlalchemy import Engine, text

from app.storage.port import PollJob, PollJobState, PollStatus, PollTrigger
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import Build, WaitSpy, jobs, started
from tests.storage.conftest import database_url_for_tests
from tests.support.jobs import (
    AN_HOUR,
    DEADLINE_SECONDS,
    FakeClock,
    enqueue,
    read_runners,
)


def test_step_polls_the_namespace(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure the startup job polls the pollable registrations."""
    runner = build()
    runner.start()

    job = runner.step(0)

    assert job is not None
    assert job.state is PollJobState.DONE
    assert job.runner_id == "runner-test"
    assert [(o.source_id, o.status) for o in job.outcome] == [
        ("one", PollStatus.OK)
    ]


def test_claim_rechecks_the_source_against_the_runner_config(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure a job for a source the runner cannot poll fails."""
    runner = started(build)
    for source_id in ("remote", "ghost", "pushonly"):
        enqueue(provider, source_id)

    ran = [runner.step(0) for _ in range(3)]

    codes = [job.error.code for job in ran if job and job.error]
    assert codes == ["source_not_found", "source_not_found", "not_pollable"]
    assert all(job and job.state is PollJobState.FAILED for job in ran)


def test_runner_never_runs_another_namespace_job(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure a job of another namespace stays pending."""
    runner = started(build)
    theirs = enqueue(provider, None, "second")

    assert runner.step(0) is None
    (pending,) = [job for job in jobs(provider) if job.id == theirs.id]
    assert pending.state is PollJobState.PENDING


def test_notify_wakes_an_hour_long_wait(
    build: Build, provider: PostgresStoreProvider
) -> None:
    """Ensure an enqueue wakes the waiting runner within the deadline."""
    with RunnerLease(database_url_for_tests(), "test") as lease:
        spy = WaitSpy(lease)
        runner = started(build, lease=spy)
        for _ in range(10):
            if spy.idle.is_set():
                break
            runner.step(0)  # drains the startup job's own NOTIFY
        spy.idle.clear()
        stepped: list[PollJob | None] = []
        waiter = threading.Thread(
            target=lambda: stepped.append(runner.step(AN_HOUR))
        )
        waiter.start()
        assert spy.idle.wait(DEADLINE_SECONDS), "the runner never waited"

        requested = enqueue(provider, "one")
        waiter.join(DEADLINE_SECONDS)

        assert not waiter.is_alive(), "the NOTIFY did not wake the runner"
        assert stepped == [None]
        ran = runner.step(0)
        assert ran is not None and ran.id == requested.id
        runner.close()


def test_schedule_counts_from_the_last_namespace_poll(
    build: Build, provider: PostgresStoreProvider, clock: FakeClock
) -> None:
    """Ensure the next scheduled poll is due an interval after the last."""
    runner = build(poll_interval_minutes=15)
    runner.start()
    first = runner.step(0)
    assert first is not None and first.finished_at is not None
    next_poll_at = read_runners(provider)["test"].next_poll_at

    clock.advance(14 * 60)
    early = runner.step(0)
    clock.advance(60)
    due = runner.step(0)

    assert next_poll_at == first.finished_at + datetime.timedelta(minutes=15)
    assert early is None
    assert due is not None and due.trigger is PollTrigger.SCHEDULE
    assert due.id != first.id


def test_single_source_job_does_not_move_the_schedule(
    build: Build, provider: PostgresStoreProvider, clock: FakeClock
) -> None:
    """Ensure only whole-namespace polls restart the interval."""
    runner = started(build, poll_interval_minutes=15)
    clock.advance(10 * 60)
    enqueue(provider, "one")
    single = runner.step(0)
    clock.advance(5 * 60)

    due = runner.step(0)

    assert single is not None and single.source_id == "one"
    assert due is not None and due.trigger is PollTrigger.SCHEDULE


def test_zero_interval_polls_on_request_only(
    build: Build, provider: PostgresStoreProvider, clock: FakeClock
) -> None:
    """Ensure interval 0 schedules nothing after the startup job."""
    runner = started(build, poll_interval_minutes=0)
    clock.advance(24 * 3600)

    assert runner.step(0) is None
    assert [job.state for job in jobs(provider)] == [PollJobState.DONE]
    assert read_runners(provider)["test"].next_poll_at is None


def finished_job(
    provider: PostgresStoreProvider, engine: Engine, days_ago: int
) -> PollJob:
    """
    Leave a finished job of namespace ``test``.

    :param provider: Store provider.
    :param engine: Engine on the test database.
    :param days_ago: How long ago it was requested and finished.
    :returns: The job.
    """
    pending = enqueue(provider, f"old-{uuid.uuid4()}")
    with provider.unit_of_work() as store:
        store.claim_poll_job(pending.id, "earlier")
        job = store.finish_poll_job(pending.id, (), None)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE poll_job SET "
                "requested_at = requested_at - make_interval(days => :d), "
                "started_at = started_at - make_interval(days => :d), "
                "finished_at = finished_at - make_interval(days => :d) "
                "WHERE id = :id"
            ),
            {"d": days_ago, "id": job.id},
        )
    return job


def test_old_jobs_are_pruned_at_most_hourly(
    build: Build,
    provider: PostgresStoreProvider,
    engine: Engine,
    clock: FakeClock,
) -> None:
    """Ensure jobs past seven days go, the recent ones stay."""
    expired = finished_job(provider, engine, 8)
    recent = finished_job(provider, engine, 6)
    runner = started(build)
    after_start = {job.id for job in jobs(provider)}
    later = finished_job(provider, engine, 8)

    clock.advance(10 * 60)
    runner.step(0)
    within_the_hour = {job.id for job in jobs(provider)}
    clock.advance(3600)
    runner.step(0)
    after_the_hour = {job.id for job in jobs(provider)}

    assert expired.id not in after_start and recent.id in after_start
    assert later.id in within_the_hour
    assert later.id not in after_the_hour and recent.id in after_the_hour
