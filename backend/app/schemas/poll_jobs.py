"""
Request and response models of the poll jobs and ingest runners.

- :class:`PollJobIn` -- body of ``POST /api/v1/spaces/{space}/sources/
  jobs``.
- :class:`PollJobOut` -- a poll job (that route, and ``GET
  /api/v1/spaces/{space}/sources/jobs/{job_id}``).
- :class:`SpaceRunnerOut` / :class:`RunnerOut` -- ``GET
  /api/v1/sources/runners``.

Response field names match the :mod:`app.services.poll_jobs` views and
the storage values they carry (``from_attributes=True``); see
:mod:`app.schemas` for the convention. The runner's instance id is
never part of a response.
"""

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.services.runner_status import JobRunnerState, RunnerState
from app.storage.port import (
    PollJobState,
    PollStatus,
    PollTrigger,
    RunnerActivity,
)


class PollJobIn(BaseModel):
    """Body of ``POST /api/v1/spaces/{space}/sources/jobs``."""

    model_config = ConfigDict(extra="forbid")

    source_id: str | None = Field(
        default=None,
        description="The registration to poll; omitted or null: every "
        "registration of the space.",
    )


class JobOutcomeOut(BaseModel):
    """The poll of one registration by a job."""

    model_config = ConfigDict(from_attributes=True)

    source_id: str
    status: PollStatus
    run_id: uuid.UUID | None


class JobErrorOut(BaseModel):
    """Why a job failed as a whole."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    message: str


class PollJobOut(BaseModel):
    """A poll job of a space's ingest runner."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    space: str
    source_id: str | None = Field(
        description="The polled registration; null for the whole space."
    )
    trigger: PollTrigger
    state: PollJobState
    requested_at: datetime.datetime
    started_at: datetime.datetime | None
    finished_at: datetime.datetime | None
    requested_by_display: str | None
    outcome: list[JobOutcomeOut]
    error: JobErrorOut | None
    runner: JobRunnerState = Field(
        description="Whether a runner will run the space's jobs: "
        "`none` when no runner is running."
    )


class RunnerOut(BaseModel):
    """A space's ingest runner as it last reported itself."""

    model_config = ConfigDict(from_attributes=True)

    started_at: datetime.datetime
    heartbeat_at: datetime.datetime
    stopped_at: datetime.datetime | None
    poll_interval_minutes: int = Field(
        description="Its schedule; 0 polls on request only."
    )
    next_poll_at: datetime.datetime | None
    activity: RunnerActivity


class SpaceRunnerOut(BaseModel):
    """A space's ingest runner and its newest poll jobs."""

    model_config = ConfigDict(from_attributes=True)

    space: str
    expected: bool = Field(
        description="Whether the space has a pollable registration, "
        "so it needs a runner."
    )
    state: RunnerState
    runner: RunnerOut | None
    jobs: list[PollJobOut] = Field(description="The newest jobs, newest first.")
