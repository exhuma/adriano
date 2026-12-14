"""
"Poll now" from the web: poll jobs for the namespaces' ingest runners.

The web never polls: it holds no source openers and no source secrets.
:func:`request_poll` checks a request against the effective
configuration the web loaded, then enqueues a poll job, which wakes the
namespace's ingest runner when the unit of work commits. A pending job
that covers the request (the same registration, or the whole
namespace) is returned instead of a new one. A synced web state is not
required: the runner checks the job again against its own
configuration when it claims it
(:func:`app.services.ingest_jobs.request_problem`).

Every namespace check uses the caller's source visibility
(:attr:`~app.auth.access.CallerAccess.sources_visibility`): a namespace
the caller can neither read nor operate answers exactly like one that
is not configured, and a job of such a namespace, or of another
namespace than the one asked for, exactly like an unknown job.
Requesting a poll also needs ``operate`` on the namespace.

:func:`get_job` and :func:`namespace_runners` show the jobs and runners
of the visible namespaces; :func:`runners_health` sums the runners up
for ``/healthz`` without naming a namespace. Their states come from
:mod:`app.services.runner_status`.

Public API: :data:`JOBS_PER_NAMESPACE`, :class:`PollRequest`,
:class:`PollJobView`, :class:`NamespaceRunnerView`,
:func:`request_poll`, :func:`get_job`, :func:`namespace_runners`,
:func:`runners_health`.
"""

import datetime
import uuid
from collections import defaultdict
from dataclasses import dataclass

from app.auth.access import CallerAccess
from app.catalog_config import CatalogConfig, ConfigFileStatus
from app.domain.visibility import Visibility
from app.errors import (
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
    "JOBS_PER_NAMESPACE",
    "NamespaceRunnerView",
    "PollJobView",
    "PollRequest",
    "get_job",
    "namespace_runners",
    "request_poll",
    "runners_health",
]

#: How many of each namespace's newest jobs :func:`namespace_runners`
#: shows.
JOBS_PER_NAMESPACE = 10


@dataclass(frozen=True, slots=True)
class PollRequest:
    """
    A caller's request to poll a namespace now.

    :param namespace: The namespace.
    :param source_id: One registration, ``None`` for the whole
        namespace.
    :param requested_by: The caller's display name (nothing else of the
        caller is stored).
    """

    namespace: str
    source_id: str | None
    requested_by: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PollJobView:
    """
    A poll job as the web shows it.

    :param id: Job id.
    :param namespace: Namespace whose runner runs it.
    :param source_id: Registration to poll, ``None`` for the namespace.
    :param trigger: Who asked.
    :param state: Lifecycle state.
    :param requested_at: When it was requested.
    :param started_at: When a runner claimed it.
    :param finished_at: When it ended.
    :param requested_by_display: Display name of the requester, if any.
    :param outcome: One entry per polled registration.
    :param error: Why it failed as a whole, if it did.
    :param runner: Whether a runner will run the namespace's jobs:
        ``ok``, ``stale`` or ``none``
        (:func:`~app.services.runner_status.job_runner_state`).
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
    outcome: tuple[JobOutcome, ...]
    error: JobError | None
    runner: RunnerState

    @classmethod
    def of(cls, job: PollJob, runner: RunnerRecord | None) -> PollJobView:
        """
        Describe a job; the runner's instance id is left out.

        :param job: The stored job.
        :param runner: Its namespace's runner row, if any.
        :returns: The view.
        """
        return cls(
            id=job.id,
            namespace=job.namespace,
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
class NamespaceRunnerView:
    """
    A namespace's ingest runner and newest jobs.

    :param namespace: Namespace id.
    :param expected: Whether the namespace has a pollable registration,
        so it needs a runner.
    :param state: ``ok``, ``stale``, ``none`` or ``stopped``
        (:func:`~app.services.runner_status.runner_state`).
    :param runner: Its runner row, ``None`` if none ever started.
    :param jobs: Its newest jobs, newest first.
    """

    namespace: str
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
            hint="fix the catalog file (adriano check-config) and restart "
            "Adriano",
        )
    return config


def _operated_scope(
    config: CatalogConfig, namespace: str, access: CallerAccess
) -> IngestScope:
    """
    Select the registrations of a namespace the caller operates.

    :param config: The effective configuration.
    :param namespace: The namespace asked for.
    :param access: What the caller may read and operate.
    :returns: The namespace's registrations.
    :raises UnknownOrHiddenError: If the namespace is not configured or
        the caller can neither read nor operate it (the same answer,
        code ``namespace_not_found``).
    :raises ForbiddenError: If the caller can only read it.
    """
    visible = access.sources_visibility.reads_fully(namespace)
    if not visible or config.get_namespace(namespace) is None:
        raise UnknownOrHiddenError(
            "namespace not found", code="namespace_not_found"
        )
    if not access.can_operate(namespace):
        raise ForbiddenError(
            "the 'operate' permission on this namespace is required; ask "
            "an administrator for a role that grants it",
            code="permission_required",
        )
    return IngestScope.of(config, namespace)


def _check_pollable(scope: IngestScope, source_id: str | None) -> None:
    """
    Refuse a request that leaves the runner nothing to poll.

    :param scope: The namespace's registrations.
    :param source_id: One registration, ``None`` for all.
    :raises UnknownOrHiddenError: If *source_id* is not a registration
        of the namespace (code ``source_not_found``).
    :raises ConflictError: If it cannot be polled, or the namespace has
        no pollable registration (code ``not_pollable``).
    """
    problem = request_problem(scope, source_id)
    if problem is not None:
        raise request_error(problem)
    if source_id is None and not any(s.pollable for s in scope.sources):
        raise ConflictError(
            "nothing to poll: the namespace has no enabled registration "
            "with poll intake",
            code=NOT_POLLABLE,
        )


def _runner(
    store: CatalogStore, namespace: str, visibility: Visibility
) -> RunnerRecord | None:
    """
    Read the runner row of a visible namespace.

    :param store: Unit-of-work store.
    :param namespace: The namespace.
    :param visibility: What the caller may see.
    :returns: The row, if any.
    """
    rows = store.list_runners(STALE_AFTER, visibility=visibility)
    return next((row for row in rows if row.namespace == namespace), None)


def request_poll(
    provider: CatalogStoreProvider,
    config: CatalogConfig | None,
    access: CallerAccess,
    request: PollRequest,
) -> PollJobView:
    """
    Ask a namespace's runner to poll it, or one of its registrations.

    :param provider: Storage provider.
    :param config: The effective configuration of the web.
    :param access: What the caller may read and operate.
    :param request: What to poll, and who asks.
    :returns: The new pending job, or the pending one that covers the
        request.
    :raises ConfigUnavailableError: If the catalog file is not loaded.
    :raises UnknownOrHiddenError: If the namespace is unknown or hidden
        (``namespace_not_found``), or the registration is not one of
        the namespace (``source_not_found``).
    :raises ForbiddenError: If the caller does not operate the
        namespace.
    :raises ConflictError: If nothing requested can be polled.
    """
    scope = _operated_scope(_loaded(config), request.namespace, access)
    _check_pollable(scope, request.source_id)
    job_request = PollJobRequest(
        namespace=request.namespace,
        source_id=request.source_id,
        trigger=PollTrigger.API,
        requested_by_display=request.requested_by,
    )
    visibility = access.sources_visibility
    with provider.unit_of_work() as store:
        job = store.enqueue_poll_job(job_request)
        runner = _runner(store, request.namespace, visibility)
    return PollJobView.of(job, runner)


def get_job(
    provider: CatalogStoreProvider,
    namespace: str,
    job_id: uuid.UUID,
    visibility: Visibility,
) -> PollJobView:
    """
    Read one job of a visible namespace.

    :param provider: Storage provider.
    :param namespace: The namespace asked for.
    :param job_id: Job id.
    :param visibility: The caller's source visibility.
    :returns: The job.
    :raises UnknownOrHiddenError: If no such job is visible in the
        namespace: unknown or hidden namespace, unknown job, or a job of
        another namespace (one answer, code ``job_not_found``).
    """
    with provider.unit_of_work() as store:
        job = store.get_poll_job(job_id, visibility=visibility)
        runner = _runner(store, namespace, visibility)
    if job is None or job.namespace != namespace:
        raise UnknownOrHiddenError("poll job not found", code="job_not_found")
    return PollJobView.of(job, runner)


def _expected(config: CatalogConfig) -> frozenset[str]:
    """
    List the namespaces that need a runner.

    :param config: The effective configuration.
    :returns: The namespaces with a pollable registration.
    """
    return frozenset(s.namespace for s in config.sources if s.pollable)


def namespace_runners(
    provider: CatalogStoreProvider,
    config: CatalogConfig | None,
    visibility: Visibility,
) -> list[NamespaceRunnerView]:
    """
    Describe the runner and newest jobs of every visible namespace.

    :param provider: Storage provider.
    :param config: The effective configuration of the web.
    :param visibility: The caller's source visibility.
    :returns: One view per configured namespace the visibility shows,
        in configuration order.
    """
    if config is None:
        return []
    with provider.unit_of_work() as store:
        rows = store.list_runners(STALE_AFTER, visibility=visibility)
        jobs = store.list_poll_jobs(JOBS_PER_NAMESPACE, visibility=visibility)
    runners = {row.namespace: row for row in rows}
    by_namespace: dict[str, list[PollJob]] = defaultdict(list)
    for job in jobs:
        by_namespace[job.namespace].append(job)
    expected = _expected(config)
    return [
        NamespaceRunnerView(
            namespace=namespace.id,
            expected=namespace.id in expected,
            state=runner_state(runners.get(namespace.id)),
            runner=runners.get(namespace.id),
            jobs=tuple(
                PollJobView.of(job, runners.get(namespace.id))
                for job in by_namespace[namespace.id]
            ),
        )
        for namespace in config.namespaces
        if visibility.reads_fully(namespace.id)
    ]


def runners_health(
    provider: CatalogStoreProvider, config: CatalogConfig
) -> RunnerState:
    """
    Sum up the runners of every namespace that needs one.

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
