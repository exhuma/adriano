"""
Tests for the runner heartbeat.

It is written only while the loop is healthy, and only to the
runner's own row; an unhealthy loop ends the process (an injected
recorder stands in for ``os._exit``).

Time is a fake monotonic clock; the thread test waits on a deadline,
never a fixed sleep.
"""

import logging
import threading
import time
import uuid
from pathlib import Path

import pytest

from app.runner_composition import BestEffortWrites
from app.services.runner_heartbeat import (
    HUNG_EXIT_CODE,
    HUNG_JOB_SECONDS,
    HeartbeatTarget,
    LoopHealth,
    RunnerHeartbeat,
)
from app.services.runner_status import STALE_AFTER_SECONDS
from app.storage.port import RunnerActivity
from app.storage.postgres.store import PostgresStoreProvider
from tests.support.jobs import (
    DEADLINE_SECONDS,
    FakeClock,
    nowhere_provider,
    read_runners,
    start_runner,
)


def heartbeat(
    provider: PostgresStoreProvider,
    health: LoopHealth,
    tmp_path: Path,
    exits: list[int] | None = None,
) -> RunnerHeartbeat:
    """
    Build the heartbeat of runner ``runner-test``.

    :param provider: Store provider.
    :param health: The loop's health.
    :param tmp_path: Temporary directory (liveness file ``alive``).
    :param exits: Receives the exit codes the watchdog asks for.
    :returns: The heartbeat, thread not started.
    """
    target = HeartbeatTarget("test", "runner-test", tmp_path / "alive")
    codes = [] if exits is None else exits
    return RunnerHeartbeat(
        BestEffortWrites(provider), health, target, codes.append
    )


def test_beat_records_the_activity_and_touches_the_file(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a healthy beat writes idle, then the running job."""
    start_runner(provider, "test", "runner-test")
    health = LoopHealth(FakeClock())
    beating = heartbeat(provider, health, tmp_path)
    job_id = uuid.uuid4()

    idle = beating.beat()
    idle_row = read_runners(provider)["test"]
    health.job_started(job_id)
    polling = beating.beat()
    polling_row = read_runners(provider)["test"]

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


def test_stalled_loop_withholds_the_heartbeat_and_exits(
    provider: PostgresStoreProvider,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Ensure no row write, no file, and an exit without progress."""
    start_runner(provider, "test", "runner-test")
    clock = FakeClock()
    health = LoopHealth(clock)
    exits: list[int] = []
    beating = heartbeat(provider, health, tmp_path, exits)
    clock.advance(STALE_AFTER_SECONDS)

    with caplog.at_level(logging.CRITICAL):
        beaten = beating.beat()

    assert beaten is False
    assert exits == [HUNG_EXIT_CODE]
    assert "runner loop is stuck" in caplog.text
    assert not (tmp_path / "alive").exists()
    unchanged = read_runners(provider)["test"]
    assert unchanged.heartbeat_at == unchanged.started_at


def test_running_job_keeps_the_heartbeat_until_it_counts_as_hung(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a long job beats for 30 minutes, then the runner exits."""
    start_runner(provider, "test", "runner-test")
    clock = FakeClock()
    health = LoopHealth(clock)
    exits: list[int] = []
    beating = heartbeat(provider, health, tmp_path, exits)
    health.job_started(uuid.uuid4())

    clock.advance(HUNG_JOB_SECONDS - 1)
    long_job = beating.beat()
    touched = (tmp_path / "alive").exists()
    (tmp_path / "alive").unlink()
    exits_while_long = list(exits)
    clock.advance(1)
    hung_job = beating.beat()

    assert (long_job, touched, exits_while_long) == (True, True, [])
    assert hung_job is False
    assert exits == [HUNG_EXIT_CODE]
    assert not (tmp_path / "alive").exists()


def test_heartbeat_leaves_the_row_of_another_instance(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a runner whose row was taken over stops touching the file."""
    start_runner(provider, "test", "successor")
    beating = heartbeat(provider, LoopHealth(FakeClock()), tmp_path)

    beaten = beating.beat()

    assert beaten is False
    assert not (tmp_path / "alive").exists()
    assert read_runners(provider)["test"].instance_id == "successor"


def test_unreachable_database_skips_the_heartbeat(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Ensure a database error is logged and the file left alone."""
    beating = heartbeat(nowhere_provider(), LoopHealth(FakeClock()), tmp_path)

    with caplog.at_level(logging.WARNING):
        beaten = beating.beat()

    assert beaten is False
    assert not (tmp_path / "alive").exists()
    assert "heartbeat not written: OperationalError" in caplog.text


def test_thread_beats_at_once_and_stops(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure the first beat comes at once and the thread ends on stop."""
    start_runner(provider, "test", "runner-test")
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
