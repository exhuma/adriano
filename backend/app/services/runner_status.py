"""
Liveness of the ingest runners, as the web shows it.

A runner writes a heartbeat every :data:`HEARTBEAT_SECONDS` while its
loop is healthy (:mod:`app.services.runner_heartbeat`). The storage
computes whether it is alive by the database clock: not stopped and a
heartbeat within :data:`STALE_AFTER` (pass it to
:meth:`~app.storage.port.CatalogStore.list_runners`), so the clocks of
the web and the runners never meet.

The pure functions here turn the runner rows into states:

- :func:`runner_state`: the state of one namespace's runner, ``ok``
  (alive), ``stale`` (running, but no heartbeat for
  :data:`STALE_AFTER_SECONDS`), ``stopped`` (stopped cleanly) or
  ``none`` (never started).
- :func:`job_runner_state`: whether anybody will run a namespace's
  jobs: ``ok``, ``stale`` or ``none`` (a stopped runner runs nothing).
- :func:`overall_state`: one state for every namespace that expects a
  runner (it has a pollable registration): ``ok`` when each of them
  has a live runner, also when none expects one; ``none`` when none of
  them has one; ``stale`` otherwise.

Public API: :data:`HEARTBEAT_SECONDS`, :data:`STALE_AFTER_SECONDS`,
:data:`STALE_AFTER`, :class:`RunnerState`, :data:`JobRunnerState`,
:func:`runner_state`, :func:`job_runner_state`, :func:`overall_state`.
"""

import datetime
from collections.abc import Collection, Iterable
from enum import StrEnum
from typing import Literal

from app.storage.port import RunnerRecord

#: Seconds between two heartbeats of a healthy runner.
HEARTBEAT_SECONDS = 15

#: Seconds without a heartbeat after which a runner is not alive: four
#: missed heartbeats, also the longest a healthy loop goes without
#: progress outside a job.
STALE_AFTER_SECONDS = 60

#: :data:`STALE_AFTER_SECONDS` as the storage's ``stale_after``.
STALE_AFTER = datetime.timedelta(seconds=STALE_AFTER_SECONDS)


class RunnerState(StrEnum):
    """What the web says about a namespace's runner."""

    OK = "ok"
    STALE = "stale"
    NONE = "none"
    STOPPED = "stopped"


#: Whether a runner will run a namespace's jobs: a stopped runner runs
#: nothing, so it reads ``none``.
type JobRunnerState = Literal["ok", "stale", "none"]


_JOB_STATES: dict[RunnerState, JobRunnerState] = {
    RunnerState.OK: "ok",
    RunnerState.STALE: "stale",
    RunnerState.NONE: "none",
    RunnerState.STOPPED: "none",
}


def runner_state(runner: RunnerRecord | None) -> RunnerState:
    """
    Describe one namespace's runner.

    :param runner: Its row, ``None`` if it never started.
    :returns: ``ok``, ``stale``, ``stopped`` or ``none``.
    """
    if runner is None:
        return RunnerState.NONE
    if runner.stopped_at is not None:
        return RunnerState.STOPPED
    return RunnerState.OK if runner.alive else RunnerState.STALE


def job_runner_state(runner: RunnerRecord | None) -> JobRunnerState:
    """
    Tell whether a runner will pick up a namespace's jobs.

    :param runner: The namespace's runner row, if any.
    :returns: ``ok``, ``stale`` or ``none`` (also for a stopped one).
    """
    return _JOB_STATES[runner_state(runner)]


def overall_state(
    expected: Collection[str], runners: Iterable[RunnerRecord]
) -> RunnerState:
    """
    Sum up the runners of the namespaces that expect one.

    :param expected: Namespaces with a pollable registration.
    :param runners: Runner rows (others are ignored).
    :returns: ``ok`` when every expected namespace has a live runner
        (also when none is expected), ``none`` when none of them has
        one, ``stale`` otherwise.
    """
    live = {runner.namespace for runner in runners if runner.alive}
    covered = live & set(expected)
    if len(covered) == len(set(expected)):
        return RunnerState.OK
    return RunnerState.STALE if covered else RunnerState.NONE
