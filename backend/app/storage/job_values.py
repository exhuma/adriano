"""
Value types of poll jobs and ingest runners, crossing the storage port.

A **poll job** asks the ingest runner of one namespace to poll it: the
whole namespace (``source_id`` ``None``) or one registration. Jobs go
``pending`` -> ``running`` -> ``done`` or ``failed``. A job that ran is
``done`` whatever its registrations' poll statuses (those are in its
:attr:`PollJob.outcome`); ``failed`` means the job as a whole did not
run to its end (:attr:`PollJob.error`).

An **ingest runner** row describes the runner of one namespace as it
last reported itself; whether it is alive is computed by the database
(:attr:`RunnerRecord.alive`).

Plain frozen dataclasses, independent of any ORM; kept apart from
:mod:`app.storage.values` only to keep modules small. Import them
through :mod:`app.storage.port`, which re-exports them.

Public API: :class:`PollTrigger`, :class:`PollJobState`,
:class:`RunnerActivity`, :class:`PollJobRequest`, :class:`JobOutcome`,
:class:`JobError`, :class:`PollJob`, :class:`RunnerStart`,
:class:`RunnerRecord`.
"""

import datetime
import uuid
from dataclasses import dataclass
from enum import StrEnum

from app.domain.frontmatter import JsonValue
from app.storage.values import PollStatus


class PollTrigger(StrEnum):
    """Who asked for a poll job."""

    API = "api"
    CLI = "cli"
    SCHEDULE = "schedule"


class PollJobState(StrEnum):
    """Lifecycle state of a poll job."""

    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class RunnerActivity(StrEnum):
    """What an ingest runner is doing."""

    IDLE = "idle"
    POLLING = "polling"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True, kw_only=True)
class PollJobRequest:
    """
    A request for a poll job.

    :param namespace: Namespace whose runner runs the job.
    :param source_id: Registration to poll; ``None`` for the whole
        namespace.
    :param trigger: Who asks.
    :param requested_by_display: Display name of the requester, if any;
        stored as ``{"display": ...}`` (nothing else of the requester is
        stored).
    """

    namespace: str
    source_id: str | None
    trigger: PollTrigger
    requested_by_display: str | None = None


@dataclass(frozen=True, slots=True)
class JobOutcome:
    """
    The poll of one registration by a job.

    :param source_id: Registration id.
    :param status: Its poll status.
    :param run_id: Its intake run, ``None`` when nothing ran.
    """

    source_id: str
    status: PollStatus
    run_id: uuid.UUID | None

    def to_json(self) -> JsonValue:
        """
        Serialise for storage.

        :returns: ``{"source_id", "status", "run_id"}``.
        """
        run_id = None if self.run_id is None else str(self.run_id)
        return {
            "source_id": self.source_id,
            "status": self.status.value,
            "run_id": run_id,
        }


@dataclass(frozen=True, slots=True)
class JobError:
    """
    Why a job failed as a whole.

    :param code: Machine-readable code, e.g. ``runner_lost``,
        ``source_not_found``, ``not_pollable`` or ``internal_error``.
    :param message: Readable reason (no secrets).
    """

    code: str
    message: str

    def to_json(self) -> JsonValue:
        """
        Serialise for storage.

        :returns: ``{"code", "message"}``.
        """
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True, slots=True, kw_only=True)
class PollJob:
    """
    A stored poll job.

    :param id: Job id.
    :param namespace: Namespace whose runner runs it.
    :param source_id: Registration to poll, ``None`` for the namespace.
    :param trigger: Who asked.
    :param state: Lifecycle state.
    :param requested_at: When it was requested.
    :param started_at: When a runner claimed it.
    :param finished_at: When it ended (``done`` or ``failed``).
    :param requested_by_display: Display name of the requester, if any.
    :param runner_id: Instance id of the runner that claimed it.
    :param outcome: One entry per polled registration.
    :param error: Why it failed, ``None`` unless ``failed``.
    """

    id: uuid.UUID
    namespace: str
    source_id: str | None
    trigger: PollTrigger
    state: PollJobState
    requested_at: datetime.datetime
    started_at: datetime.datetime | None
    finished_at: datetime.datetime | None
    requested_by_display: str | None
    runner_id: str | None
    outcome: tuple[JobOutcome, ...]
    error: JobError | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RunnerStart:
    """
    What a runner records about itself when it starts.

    :param namespace: Its namespace.
    :param instance_id: Its process (host, pid and a random suffix).
    :param version: Application version.
    :param poll_interval_minutes: Its schedule; ``0`` polls on request
        only.
    """

    namespace: str
    instance_id: str
    version: str
    poll_interval_minutes: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RunnerRecord:
    """
    The stored row of a namespace's runner.

    :param namespace: Its namespace.
    :param instance_id: Its process.
    :param version: Application version.
    :param poll_interval_minutes: Its schedule; ``0`` = on request only.
    :param started_at: When it started.
    :param heartbeat_at: Its latest heartbeat.
    :param stopped_at: When it stopped, ``None`` while it runs.
    :param activity: What it is doing.
    :param current_job_id: The job it runs, if any.
    :param next_poll_at: When its next scheduled poll is due, if any.
    :param alive: Not stopped and a heartbeat within the stale limit,
        by the database clock.
    """

    namespace: str
    instance_id: str
    version: str
    poll_interval_minutes: int
    started_at: datetime.datetime
    heartbeat_at: datetime.datetime
    stopped_at: datetime.datetime | None
    activity: RunnerActivity
    current_job_id: uuid.UUID | None
    next_poll_at: datetime.datetime | None
    alive: bool
