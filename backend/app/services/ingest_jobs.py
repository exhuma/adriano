"""
Run poll jobs within one namespace's ingest scope.

The ingest runner (:mod:`app.services.ingest_runner`) and the one-shot
``adriano poll`` share this code path: claim a job, check it against
the process's own configuration, poll through the namespace's
:class:`~app.services.polling.PollingService`, finish the job.

A claimed job is checked again before it runs (:func:`request_problem`,
the one check of a poll request): whoever enqueued it validated it
against their configuration, which may differ from the runner's. A
registration the runner's scope does not have fails the job with
``source_not_found``, one it cannot poll with ``not_pollable``. A
whole-namespace job always runs (it may poll nothing). A job that ran is
``done``, whatever the poll statuses of its registrations; an unexpected
error fails it with ``internal_error``.

Everyone who reads the namespace reads its jobs, so what a job stores
is fit for all of them: its outcome holds only statuses, and its error a
code with a fixed message. Neither carries a registration's
configuration error, which only the namespace's operators see.

The caller holds the namespace's runner lease, so it is the only
process claiming the namespace's jobs.

Public API: :data:`SOURCE_NOT_FOUND`, :data:`NOT_POLLABLE`,
:data:`INTERNAL_ERROR`, :class:`JobContext`, :class:`JobResult`,
:func:`request_problem`, :func:`request_error`, :func:`claim_next`,
:func:`run_job`, :func:`poll_once`.
"""

import asyncio
import logging
from dataclasses import dataclass

from app.domain.frontmatter import JsonValue
from app.errors import (
    ConflictError,
    NotFoundError,
    UnknownOrHiddenError,
)
from app.services.polling import PollingService, PollOutcome
from app.services.registrations import IngestScope
from app.storage.port import (
    CatalogStoreProvider,
    JobError,
    JobOutcome,
    PollJob,
    PollJobRequest,
    PollTrigger,
)

logger = logging.getLogger(__name__)

#: Error code: the job's registration is not in the runner's scope.
SOURCE_NOT_FOUND = "source_not_found"
#: Error code: the job's registration cannot be polled.
NOT_POLLABLE = "not_pollable"
#: Error code: the poll raised an unexpected error.
INTERNAL_ERROR = "internal_error"


@dataclass(frozen=True, slots=True)
class JobContext:
    """
    What running a namespace's jobs needs.

    :param provider: Storage provider.
    :param scope: The namespace's registrations, as synced.
    :param polling: The namespace's polling service.
    :param runner_id: Instance id of the claiming process.
    """

    provider: CatalogStoreProvider
    scope: IngestScope
    polling: PollingService
    runner_id: str


@dataclass(frozen=True, slots=True)
class JobResult:
    """
    A finished job and what its poll found.

    :param job: The finished job.
    :param outcomes: The full outcome of each polled registration
        (counts and problems; the job stores only the statuses).
    """

    job: PollJob
    outcomes: tuple[PollOutcome, ...]


def request_problem(
    scope: IngestScope, source_id: str | None
) -> JobError | None:
    """
    Check a poll request against a scope.

    The message names the registration and the namespace only, never
    why the registration cannot be polled: it is stored in the job,
    which every reader of the namespace sees, while a configuration
    error is for the namespace's operators (the Sources page shows it
    to them).

    :param scope: The namespace's registrations.
    :param source_id: The registration asked for, ``None`` for all.
    :returns: Why it cannot run, or ``None``.
    """
    if source_id is None:
        return None
    source = next((s for s in scope.sources if s.id == source_id), None)
    if source is None:
        return JobError(
            SOURCE_NOT_FOUND,
            f"no source registration {source_id!r} in namespace "
            f"{scope.namespace!r}",
        )
    if not source.pollable:
        return JobError(
            NOT_POLLABLE,
            f"source {source_id!r} cannot be polled: it is disabled or has "
            "no poll intake (see the Sources page)",
        )
    return None


def request_error(problem: JobError) -> NotFoundError | ConflictError:
    """
    Build the error that refuses a poll request.

    :param problem: What :func:`request_problem` found.
    :returns: A 404 :class:`~app.errors.UnknownOrHiddenError` for
        ``source_not_found`` (also for a registration of another
        namespace), else a 409 :class:`~app.errors.ConflictError`.
    """
    if problem.code == SOURCE_NOT_FOUND:
        return UnknownOrHiddenError(problem.message, code=problem.code)
    return ConflictError(problem.message, code=problem.code)


def claim_next(context: JobContext) -> PollJob | None:
    """
    Claim the oldest pending job of the namespace.

    :param context: The namespace's job context.
    :returns: The running job, or ``None``.
    """
    with context.provider.unit_of_work() as store:
        return store.claim_next_poll_job(
            context.scope.namespace, context.runner_id
        )


async def _poll(polling: PollingService, job: PollJob) -> list[PollOutcome]:
    """
    Poll what a job asks for.

    :param polling: The namespace's polling service.
    :param job: The running job.
    :returns: One outcome per polled registration.
    """
    trigger: JsonValue = {"trigger": job.trigger.value, "job_id": str(job.id)}
    if job.source_id is None:
        return await polling.poll_all(trigger=trigger)
    return [await polling.poll_source(job.source_id, trigger=trigger)]


def run_job(context: JobContext, job: PollJob) -> JobResult:
    """
    Check, run and finish a claimed job.

    Blocking: starts an event loop of its own for the poll.

    :param context: The namespace's job context.
    :param job: The job, claimed by this process.
    :returns: The finished job and the poll outcomes.
    """
    error = request_problem(context.scope, job.source_id)
    outcomes: tuple[PollOutcome, ...] = ()
    if error is None:
        try:
            outcomes = tuple(asyncio.run(_poll(context.polling, job)))
        except Exception:
            logger.exception("poll job %s failed unexpectedly", job.id)
            error = JobError(
                INTERNAL_ERROR, "unexpected error; see the runner log"
            )
    stored = [JobOutcome(o.source_id, o.status, o.run_id) for o in outcomes]
    with context.provider.unit_of_work() as store:
        finished = store.finish_poll_job(job.id, stored, error)
    logger.info("poll job %s %s", job.id, finished.state)
    return JobResult(finished, outcomes)


def poll_once(context: JobContext, source_id: str | None) -> JobResult:
    """
    Request a ``cli`` job and run it now (``adriano poll``).

    The request is checked first, so a bad one leaves no job behind. A
    pending job that covers it (the same scope, or the whole namespace)
    is run instead of a new one.

    :param context: The namespace's job context; the caller holds the
        namespace's lease.
    :param source_id: The registration to poll, ``None`` for all.
    :returns: The finished job and the poll outcomes.
    :raises NotFoundError: If the scope has no such registration.
    :raises ConflictError: If the registration cannot be polled.
    :raises RuntimeError: If another process claimed the job.
    """
    problem = request_problem(context.scope, source_id)
    if problem is not None:
        raise request_error(problem)
    request = PollJobRequest(
        namespace=context.scope.namespace,
        source_id=source_id,
        trigger=PollTrigger.CLI,
    )
    with context.provider.unit_of_work() as store:
        pending = store.enqueue_poll_job(request)
        job = store.claim_poll_job(pending.id, context.runner_id)
    if job is None:
        raise RuntimeError(f"poll job {pending.id} was claimed elsewhere")
    return run_job(context, job)
