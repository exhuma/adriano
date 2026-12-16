"""Tests for the ingest-runner rows of the PostgreSQL store."""

import datetime
import uuid

from sqlalchemy import Engine

from app.domain.visibility import Visibility
from app.services.runner_status import STALE_AFTER_SECONDS
from app.storage.port import RunnerActivity
from app.storage.postgres.store import PostgresStoreProvider
from tests.support.jobs import backdate_heartbeat, read_runners, start_runner


def test_started_runner_is_alive_and_idle(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a start records the runner as alive and idle."""
    start_runner(provider)

    row = read_runners(provider)["test"]

    assert (row.instance_id, row.version, row.poll_interval_minutes) == (
        "host:1:aa",
        "1.2.3",
        15,
    )
    assert row.alive is True
    assert row.activity is RunnerActivity.IDLE
    assert (row.stopped_at, row.current_job_id, row.next_poll_at) == (
        None,
        None,
        None,
    )


def test_restart_replaces_a_stopped_row(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a new runner takes over the namespace's row."""
    start_runner(provider, instance_id="old")
    with provider.unit_of_work() as store:
        store.stop_runner("test", "old")

    start_runner(provider, instance_id="new")

    row = read_runners(provider)["test"]
    assert (row.instance_id, row.stopped_at, row.alive) == ("new", None, True)


def test_heartbeat_records_activity_of_its_own_row_only(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a heartbeat of another instance changes nothing."""
    start_runner(provider, instance_id="current")
    job_id = uuid.uuid4()

    with provider.unit_of_work() as store:
        own = store.heartbeat_runner(
            "test", "current", RunnerActivity.POLLING, job_id
        )
        foreign = store.heartbeat_runner(
            "test", "previous", RunnerActivity.IDLE, None
        )

    row = read_runners(provider)["test"]
    assert (own, foreign) == (True, False)
    assert (row.activity, row.current_job_id) == (
        RunnerActivity.POLLING,
        job_id,
    )


def test_stopped_runner_is_not_alive(provider: PostgresStoreProvider) -> None:
    """Ensure a stop is recorded and ends the heartbeats."""
    start_runner(provider)

    with provider.unit_of_work() as store:
        store.stop_runner("test", "host:1:aa")
        beat = store.heartbeat_runner(
            "test", "host:1:aa", RunnerActivity.IDLE, None
        )

    row = read_runners(provider)["test"]
    assert row.stopped_at is not None
    assert row.activity is RunnerActivity.IDLE
    assert (row.alive, beat) == (False, False)


def test_old_heartbeat_is_not_alive(
    engine: Engine, provider: PostgresStoreProvider
) -> None:
    """Ensure liveness is computed by the database from the heartbeat."""
    start_runner(provider)
    backdate_heartbeat(engine, "test", STALE_AFTER_SECONDS + 1)

    assert read_runners(provider)["test"].alive is False


def test_next_poll_is_recorded(provider: PostgresStoreProvider) -> None:
    """Ensure the next scheduled poll can be set and cleared."""
    start_runner(provider)
    due = datetime.datetime(2030, 1, 1, tzinfo=datetime.UTC)

    with provider.unit_of_work() as store:
        store.set_next_poll("test", "host:1:aa", due)
    scheduled = read_runners(provider)["test"].next_poll_at
    with provider.unit_of_work() as store:
        store.set_next_poll("test", "host:1:aa", None)

    assert scheduled == due
    assert read_runners(provider)["test"].next_poll_at is None


def test_list_runners_hides_other_namespaces(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure only runners of fully visible namespaces are listed."""
    start_runner(provider, "test")
    start_runner(provider, "second", "host:2:bb")
    published_only = Visibility(
        full=frozenset({"test"}), published=frozenset({"second"})
    )

    listed = read_runners(provider, published_only)

    assert list(listed) == ["test"]
