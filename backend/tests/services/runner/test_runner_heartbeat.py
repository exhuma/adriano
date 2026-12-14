"""
Tests for the runner heartbeat.

It is written only while the loop is healthy, and only to the
runner's own row.

Time is a fake monotonic clock; the thread test waits on a deadline,
never a fixed sleep.
"""

import logging
import threading
import time
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

from app.runner_composition import BestEffortWrites
from app.services.runner_heartbeat import (
    HUNG_JOB_SECONDS,
    HeartbeatTarget,
    LoopHealth,
    RunnerHeartbeat,
)
from app.services.runner_status import STALE_AFTER, STALE_AFTER_SECONDS
from app.storage.port import RunnerActivity, RunnerRecord, RunnerStart
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import DEADLINE_SECONDS, FakeClock
from tests.storage.conftest import EVERYTHING


def record_start(
    provider: PostgresStoreProvider, instance_id: str = "runner-test"
) -> None:
    """
    Record a runner of namespace ``test``.

    :param provider: Store provider.
    :param instance_id: The process that owns the row.
    """
    with provider.unit_of_work() as store:
        store.upsert_runner(
            RunnerStart(
                namespace="test",
                instance_id=instance_id,
                version="1.0",
                poll_interval_minutes=15,
            )
        )


def row(provider: PostgresStoreProvider) -> RunnerRecord:
    """
    Read the runner row of namespace ``test``.

    :param provider: Store provider.
    :returns: The row.
    """
    with provider.unit_of_work() as store:
        (found,) = store.list_runners(STALE_AFTER, visibility=EVERYTHING)
    return found


def heartbeat(
    provider: PostgresStoreProvider, health: LoopHealth, tmp_path: Path
) -> RunnerHeartbeat:
    """
    Build the heartbeat of runner ``runner-test``.

    :param provider: Store provider.
    :param health: The loop's health.
    :param tmp_path: Temporary directory (liveness file ``alive``).
    :returns: The heartbeat, thread not started.
    """
    target = HeartbeatTarget("test", "runner-test", tmp_path / "alive")
    return RunnerHeartbeat(BestEffortWrites(provider), health, target)


def test_beat_records_the_activity_and_touches_the_file(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a healthy beat writes idle, then the running job."""
    record_start(provider)
    health = LoopHealth(FakeClock())
    beating = heartbeat(provider, health, tmp_path)
    job_id = uuid.uuid4()

    idle = beating.beat()
    idle_row = row(provider)
    health.job_started(job_id)
    polling = beating.beat()
    polling_row = row(provider)

    assert (idle, polling) == (True, True)
    assert (tmp_path / "alive").exists()
    assert (idle_row.activity, idle_row.current_job_id) == (
        RunnerActivity.IDLE,
        None,
    )
    assert (polling_row.activity, polling_row.current_job_id) == (
        RunnerActivity.POLLING,
        job_id,
    )


def test_stalled_loop_withholds_the_heartbeat(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure no row write and no file without progress for a minute."""
    record_start(provider)
    clock = FakeClock()
    health = LoopHealth(clock)
    beating = heartbeat(provider, health, tmp_path)
    clock.advance(STALE_AFTER_SECONDS)

    beaten = beating.beat()

    assert beaten is False
    assert not (tmp_path / "alive").exists()
    assert row(provider).heartbeat_at == row(provider).started_at


def test_running_job_keeps_the_heartbeat_until_it_counts_as_hung(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a long job beats for 30 minutes, then the heartbeat stops."""
    record_start(provider)
    clock = FakeClock()
    health = LoopHealth(clock)
    beating = heartbeat(provider, health, tmp_path)
    health.job_started(uuid.uuid4())

    clock.advance(HUNG_JOB_SECONDS - 1)
    long_job = beating.beat()
    touched = (tmp_path / "alive").exists()
    (tmp_path / "alive").unlink()
    clock.advance(1)
    hung_job = beating.beat()

    assert (long_job, touched) == (True, True)
    assert hung_job is False
    assert not (tmp_path / "alive").exists()


def test_heartbeat_leaves_the_row_of_another_instance(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a runner whose row was taken over stops touching the file."""
    record_start(provider, instance_id="successor")
    beating = heartbeat(provider, LoopHealth(FakeClock()), tmp_path)

    beaten = beating.beat()

    assert beaten is False
    assert not (tmp_path / "alive").exists()
    assert row(provider).instance_id == "successor"


def test_unreachable_database_skips_the_heartbeat(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Ensure a database error is logged and the file left alone."""
    nowhere = create_engine(
        "postgresql+psycopg://adriano@127.0.0.1:1/adriano", poolclass=NullPool
    )
    beating = heartbeat(
        PostgresStoreProvider(nowhere), LoopHealth(FakeClock()), tmp_path
    )

    with caplog.at_level(logging.WARNING):
        beaten = beating.beat()

    assert beaten is False
    assert not (tmp_path / "alive").exists()
    assert "heartbeat not written: OperationalError" in caplog.text


def test_thread_beats_at_once_and_stops(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure the first beat comes at once and the thread ends on stop."""
    record_start(provider)
    beating = heartbeat(provider, LoopHealth(FakeClock()), tmp_path)
    deadline = time.monotonic() + DEADLINE_SECONDS

    beating.start()
    try:
        while not (tmp_path / "alive").exists():
            assert time.monotonic() < deadline, "the thread never beat"
            time.sleep(0.05)
    finally:
        beating.stop()

    names = {thread.name for thread in threading.enumerate()}
    assert "runner-heartbeat" not in names
