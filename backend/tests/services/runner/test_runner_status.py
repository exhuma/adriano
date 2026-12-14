"""Tests for the runner states the web derives from the runner rows."""

import datetime

import pytest

from app.services.runner_status import (
    RunnerState,
    job_runner_state,
    overall_state,
    runner_state,
)
from app.storage.port import RunnerActivity, RunnerRecord

NOW = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC)


def runner(
    namespace: str = "a", *, alive: bool = True, stopped: bool = False
) -> RunnerRecord:
    """
    Build a runner row.

    :param namespace: Its namespace.
    :param alive: Whether the storage computed it alive.
    :param stopped: Whether it stopped cleanly.
    :returns: The row.
    """
    return RunnerRecord(
        namespace=namespace,
        instance_id="host:1:aa",
        version="1.0",
        poll_interval_minutes=15,
        started_at=NOW,
        heartbeat_at=NOW,
        stopped_at=NOW if stopped else None,
        activity=RunnerActivity.STOPPED if stopped else RunnerActivity.IDLE,
        current_job_id=None,
        next_poll_at=None,
        alive=alive and not stopped,
    )


@pytest.mark.parametrize(
    ("row", "state"),
    [
        (None, RunnerState.NONE),
        (runner(), RunnerState.OK),
        (runner(alive=False), RunnerState.STALE),
        (runner(stopped=True), RunnerState.STOPPED),
    ],
)
def test_runner_state_names_each_case(
    row: RunnerRecord | None, state: RunnerState
) -> None:
    """Ensure never started, alive, stale and stopped are told apart."""
    assert runner_state(row) is state


@pytest.mark.parametrize(
    ("row", "state"),
    [
        (None, RunnerState.NONE),
        (runner(), RunnerState.OK),
        (runner(alive=False), RunnerState.STALE),
        (runner(stopped=True), RunnerState.NONE),
    ],
)
def test_job_runner_state_counts_a_stopped_runner_as_none(
    row: RunnerRecord | None, state: RunnerState
) -> None:
    """Ensure a job's runner is none when its runner stopped."""
    assert job_runner_state(row) is state


@pytest.mark.parametrize(
    ("expected", "rows", "state"),
    [
        (set(), [], RunnerState.OK),
        ({"a", "b"}, [runner("a"), runner("b")], RunnerState.OK),
        (
            {"a", "b"},
            [runner("a"), runner("b", alive=False)],
            RunnerState.STALE,
        ),
        ({"a"}, [runner("a", stopped=True)], RunnerState.NONE),
        ({"a"}, [runner("c")], RunnerState.NONE),
    ],
)
def test_overall_state_sums_up_the_expected_namespaces(
    expected: set[str], rows: list[RunnerRecord], state: RunnerState
) -> None:
    """Ensure ok needs every expected runner alive, none means none is."""
    assert overall_state(expected, rows) is state
