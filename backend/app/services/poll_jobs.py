"""
"Poll now" from the web: poll jobs for the spaces' ingest runners.

The web never polls: it holds no source openers and no source secrets.
:func:`request_poll` checks a request against the effective
configuration the web loaded, then enqueues a poll job, which wakes the
space's ingest runner when the unit of work commits. A pending job
that covers the request (the same registration, or the whole
space) is returned instead of a new one. A synced web state is not
required: the runner checks the job again against its own
configuration when it claims it
(:func:`app.services.ingest_jobs.request_problem`).

Every space check uses the caller's source visibility
(:attr:`~app.auth.access.CallerAccess.sources_visibility`): a space
the caller can neither read nor operate answers exactly like one that
is not configured, and a job of such a space, or of another
space than the one asked for, exactly like an unknown job.
Requesting a poll also needs ``operate`` on the space.

:func:`get_job` and :func:`space_runners` show the jobs and runners
of the visible spaces; :func:`runners_health` sums the runners up
for ``/healthz`` without naming a space. Their states come from
:mod:`app.services.runner_status`.
"""

import datetime
import uuid
from collections import defaultdict
from dataclasses import dataclass

from app.auth.access import CallerAccess
from app.catalog_config import CatalogConfig, ConfigFileStatus
from app.domain.visibility import Visibility
from app.errors import (
    CONFIG_FILE_HINT,
    ConfigUnavailableError,
    ConflictError,
    ForbiddenError,
    UnknownOrHiddenError,
)
from app.services.ingest_jobs import (
    NOT_POLLABLE,
    request_error,
    request_problem,
)
from app.services.registrations import IngestScope
from app.services.runner_status import (
    STALE_AFTER,
    JobRunnerState,
    RunnerState,
    job_runner_state,
    overall_state,
    runner_state,
)
from app.storage.port import (
    CatalogStore,
    CatalogStoreProvider,
    JobError,
    JobOutcome,
    PollJob,
    PollJobRequest,
    PollJobState,
    PollTrigger,
    RunnerRecord,
)

__all__ = [
    "JOBS_PER_SPACE",
    "SpaceRunnerView",
    "PollJobView",
    "PollRequest",
    "get_job",
    "space_runners",
    "request_poll",
    "runners_health",
]

#: How many of each space's newest jobs :func:`space_runners`
#: shows.
JOBS_PER_SPACE = 10


@dataclass(frozen=True, slots=True)
class PollRequest:
    """
    A caller's request to poll a space now.

    :param space: The space.
    :param source_id: One registration, ``None`` for the whole
        space.
    :param requested_by: The caller's display name (nothing else of the
        caller is stored).
    """

    space: str
    source_id: str | None
    requested_by: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PollJobView:
    """
    A poll job as the web shows it.

    :param id: Job id.
    :param space: Space whose runner runs it.
    :param source_id: Registration to poll, ``None`` for the space.
    :param trigger: Who asked.
    :param state: Lifecycle state.
    :param requested_at: When it was requested.
    :param started_at: When a runner claimed it.
    :param finished_at: When it ended.
    :param requested_by_display: Display name of the requester, if any.
    :param outcome: One entry per polled registration.
    :param error: Why it failed as a whole, if it did.
    :param runner: Whether a runner will run the space's jobs:
        ``ok``, ``stale`` or ``none``
        (:func:`~app.services.runner_status.job_runner_state`).
    """

    id: uuid.UUID
    space: str
    source_id: str | None
    trigger: PollTrigger
    state: PollJobState
    requested_at: datetime.datetime
    started_at: datetime.datetime | None
    finished_at: datetime.datetime | None
    requested_by_display: str | None
    outcome: tuple[JobOutcome, ...]
    error: JobError | None
    runner: JobRunnerState

    @classmethod
    def of(cls, job: PollJob, runner: RunnerRecord | None) -> PollJobView:
        """
        Describe a job; the runner's instance id is left out.

        :param job: The stored job.
        :param runner: Its space's runner row, if any.
        :returns: The view.
        """
        return cls(
            id=job.id,
            space=job.space,
            source_id=job.source_id,
            trigger=job.trigger,
            state=job.state,
            requested_at=job.requested_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            requested_by_display=job.requested_by_display,
            outcome=job.outcome,
            error=job.error,
            runner=job_runner_state(runner),
        )


@dataclass(frozen=True, slots=True)
class SpaceRunnerView:
    """
    A space's ingest runner and newest jobs.

    :param space: Space id.
    :param expected: Whether the space has a pollable registration,
        so it needs a runner.
    :param state: ``ok``, ``stale``, ``none`` or ``stopped``
        (:func:`~app.services.runner_status.runner_state`).
    :param runner: Its runner row, ``None`` if none ever started.
    :param jobs: Its newest jobs, newest first.
    """

    space: str
    expected: bool
    state: RunnerState
    runner: RunnerRecord | None
    jobs: tuple[PollJobView, ...]


def _loaded(config: CatalogConfig | None) -> CatalogConfig:
    """
    Require a configuration whose file was loaded.

    :param config: The effective configuration, ``None`` if the
        lifespan did not run.
    :returns: The configuration.
    :raises ConfigUnavailableError: If there is none, or its file was
        missing or invalid (code ``config_unavailable``).
    """
    if config is None or config.file_status is not ConfigFileStatus.OK:
        raise ConfigUnavailableError(
            "the catalog file is not loaded, so polls cannot be requested",
            code="config_unavailable",
            hint=CONFIG_FILE_HINT,
        )
    return config


def _operated_scope(
    config: CatalogConfig, space: str, access: CallerAccess
) -> IngestScope:
    """
    Select the registrations of a space the caller operates.

    :param config: The effective configuration.
    :param space: The space asked for.
    :param access: What the caller may read and operate.
    :returns: The space's registrations.
    :raises UnknownOrHiddenError: If the space is not configured or
        the caller can neither read nor operate it (the same answer,
        code ``space_not_found``).
    :raises ForbiddenError: If the caller can only read it.
    """
    visible = access.sources_visibility.reads_fully(space)
    if not visible or config.get_space(space) is None:
        raise UnknownOrHiddenError("space not found", code="space_not_found")
    if not access.can_operate(space):
        raise ForbiddenError(
            "the 'operate' permission on this space is required; ask "
            "an administrator for a role that grants it",
            code="permission_required",
        )
    return IngestScope.of(config, space)


def _check_pollable(scope: IngestScope, source_id: str | None) -> None:
    """
    Refuse a request that leaves the runner nothing to poll.

    :param scope: The space's registrations.
    :param source_id: One registration, ``None`` for all.
    :raises UnknownOrHiddenError: If *source_id* is not a registration
        of the space (code ``source_not_found``).
    :raises ConflictError: If it cannot be polled, or the space has
        no pollable registration (code ``not_pollable``).
    """
    problem = request_problem(scope, source_id)
    if problem is not None:
        raise request_error(problem)
    if source_id is None and not any(s.pollable for s in scope.sources):
        raise ConflictError(
            "nothing to poll: the space has no enabled registration "
            "with poll intake",
            code=NOT_POLLABLE,
        )


def _runner(
    store: CatalogStore, space: str, visibility: Visibility
) -> RunnerRecord | None:
    """
    Read the runner row of a visible space.

    :param store: Unit-of-work store.
    :param space: The space.
    :param visibility: What the caller may see.
    :returns: The row, if any.
    """
    rows = store.list_runners(STALE_AFTER, visibility=visibility)
    return next((row for row in rows if row.space == space), None)


def request_poll(
    provider: CatalogStoreProvider,
    config: CatalogConfig | None,
    access: CallerAccess,
    request: PollRequest,
) -> PollJobView:
    """
    Ask a space's runner to poll it, or one of its registrations.

    :param provider: Storage provider.
    :param config: The effective configuration of the web.
    :param access: What the caller may read and operate.
    :param request: What to poll, and who asks.
    :returns: The new pending job, or the pending one that covers the
        request.
    :raises ConfigUnavailableError: If the catalog file is not loaded.
    :raises UnknownOrHiddenError: If the space is unknown or hidden
        (``space_not_found``), or the registration is not one of
        the space (``source_not_found``).
    :raises ForbiddenError: If the caller does not operate the
        space.
    :raises ConflictError: If nothing requested can be polled.
    """
    scope = _operated_scope(_loaded(config), request.space, access)
    _check_pollable(scope, request.source_id)
    job_request = PollJobRequest(
        space=request.space,
        source_id=request.source_id,
        trigger=PollTrigger.API,
        requested_by_display=request.requested_by,
    )
    visibility = access.sources_visibility
    with provider.unit_of_work() as store:
        job = store.enqueue_poll_job(job_request)
        runner = _runner(store, request.space, visibility)
    return PollJobView.of(job, runner)


def get_job(
    provider: CatalogStoreProvider,
    space: str,
    job_id: uuid.UUID,
    visibility: Visibility,
) -> PollJobView:
    """
    Read one job of a visible space.

    :param provider: Storage provider.
    :param space: The space asked for.
    :param job_id: Job id.
    :param visibility: The caller's source visibility.
    :returns: The job.
    :raises UnknownOrHiddenError: If no such job is visible in the
        space: unknown or hidden space, unknown job, or a job of
        another space (one answer, code ``job_not_found``).
    """
    with provider.unit_of_work() as store:
        job = store.get_poll_job(job_id, visibility=visibility)
        runner = _runner(store, space, visibility)
    if job is None or job.space != space:
        raise UnknownOrHiddenError("poll job not found", code="job_not_found")
    return PollJobView.of(job, runner)


def _expected(config: CatalogConfig) -> frozenset[str]:
    """
    List the spaces that need a runner.

    :param config: The effective configuration.
    :returns: The spaces with a pollable registration.
    """
    return frozenset(s.space for s in config.sources if s.pollable)


def space_runners(
    provider: CatalogStoreProvider,
    config: CatalogConfig | None,
    visibility: Visibility,
) -> list[SpaceRunnerView]:
    """
    Describe the runner and newest jobs of every visible space.

    :param provider: Storage provider.
    :param config: The effective configuration of the web.
    :param visibility: The caller's source visibility.
    :returns: One view per configured space the visibility shows,
        in configuration order.
    """
    if config is None:
        return []
    with provider.unit_of_work() as store:
        rows = store.list_runners(STALE_AFTER, visibility=visibility)
        jobs = store.list_poll_jobs(JOBS_PER_SPACE, visibility=visibility)
    runners = {row.space: row for row in rows}
    by_space: dict[str, list[PollJob]] = defaultdict(list)
    for job in jobs:
        by_space[job.space].append(job)
    expected = _expected(config)
    return [
        SpaceRunnerView(
            space=space.id,
            expected=space.id in expected,
            state=runner_state(runners.get(space.id)),
            runner=runners.get(space.id),
            jobs=tuple(
                PollJobView.of(job, runners.get(space.id))
                for job in by_space[space.id]
            ),
        )
        for space in config.spaces
        if visibility.reads_fully(space.id)
    ]


def runners_health(
    provider: CatalogStoreProvider, config: CatalogConfig
) -> RunnerState:
    """
    Sum up the runners of every space that needs one.

    :param provider: Storage provider.
    :param config: The effective configuration, loaded from its file.
    :returns: ``ok``, ``stale`` or ``none``
        (:func:`~app.services.runner_status.overall_state`).
    """
    expected = _expected(config)
    with provider.unit_of_work() as store:
        rows = store.list_runners(
            STALE_AFTER, visibility=Visibility.internal(expected)
        )
    return overall_state(expected, rows)
