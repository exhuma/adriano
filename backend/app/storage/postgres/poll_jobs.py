"""
Poll-job queries of the PostgreSQL store.

**Enqueue** inserts with ``ON CONFLICT (namespace, source_id) WHERE
state = 'pending' DO NOTHING``: the partial unique index
``uq_poll_job_pending`` is ``NULLS NOT DISTINCT``, so there is at most
one pending job per namespace and registration, and one pending
whole-namespace job. On a conflict the pending row is read back; if a
runner claimed it in between, the insert is tried again. A pending
whole-namespace job is returned for a single-registration request
before anything is inserted. Every enqueue sends ``pg_notify`` on
:data:`POLL_JOB_CHANNEL` with the namespace id as payload inside the
caller's transaction, so the runners hear of it on commit (and never
of a rolled-back one). Each runner ignores the other namespaces'
payloads.

**Claim** is ``UPDATE ... WHERE id = (SELECT ... FOR UPDATE SKIP
LOCKED LIMIT 1)``: a job another transaction is claiming is skipped,
so two claimers never get the same job.

**Hold** is ``SELECT ... FOR UPDATE`` on the job's row, matching only
while it is ``running`` and claimed by the caller; recovery
(:func:`fail_running_poll_jobs`) updates the same rows, so it waits for
a unit of work that holds one, and a hold that waited for recovery
re-reads the failed row and matches nothing. A runner that lost its
lease therefore writes nothing once the new leader recovered its job.

Times a runner writes during a job (``started_at``, ``finished_at``)
use ``clock_timestamp()``; retention is measured with the database's
``now()``.

Reads return only jobs of namespaces the caller sees fully
(:func:`~app.storage.postgres.visibility_sql.fully_visible`).

Public API: :data:`POLL_JOB_CHANNEL`, :func:`enqueue_poll_job`,
:func:`claim_next_poll_job`, :func:`claim_poll_job`,
:func:`hold_poll_job`, :func:`finish_poll_job`,
:func:`fail_running_poll_jobs`, :func:`prune_poll_jobs`,
:func:`get_poll_job`, :func:`list_poll_jobs`.
"""

import datetime
import uuid
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import (
    ColumnElement,
    RowMapping,
    Table,
    delete,
    func,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.visibility import Visibility
from app.storage.job_values import (
    JobError,
    JobOutcome,
    PollJob,
    PollJobRequest,
    PollJobState,
    PollTrigger,
)
from app.storage.postgres.models import PollJobRow
from app.storage.postgres.visibility_sql import fully_visible
from app.storage.values import PollStatus

#: The one NOTIFY channel of poll jobs; the payload is the namespace id.
#: Per-namespace channels would not fit: a namespace id may be 63
#: characters, the identifier limit.
POLL_JOB_CHANNEL = "adriano_poll_job"

JOB: Table = PollJobRow.__table__  # type: ignore[assignment]

#: Inserts tried before giving up when runners keep claiming the
#: pending job the request conflicts with.
_ENQUEUE_ATTEMPTS = 3

_PENDING = PollJobState.PENDING.value
_RUNNING = PollJobState.RUNNING.value
_FINISHED = (PollJobState.DONE.value, PollJobState.FAILED.value)


def _outcome(item: Mapping[str, Any]) -> JobOutcome:
    """
    Convert one stored outcome entry.

    :param item: ``{"source_id", "status", "run_id"}``.
    :returns: The outcome.
    """
    run_id = item["run_id"]
    return JobOutcome(
        item["source_id"],
        PollStatus(item["status"]),
        None if run_id is None else uuid.UUID(run_id),
    )


def _job(row: RowMapping) -> PollJob:
    """
    Convert a ``poll_job`` row.

    :param row: The row.
    :returns: The job.
    """
    requested_by = row["requested_by"] or {}
    error = row["error"]
    return PollJob(
        id=row["id"],
        namespace=row["namespace"],
        source_id=row["source_id"],
        trigger=PollTrigger(row["trigger"]),
        state=PollJobState(row["state"]),
        requested_at=row["requested_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        requested_by_display=requested_by.get("display"),
        runner_id=row["runner_id"],
        outcome=tuple(_outcome(item) for item in row["outcome"] or ()),
        error=None if error is None else JobError(**error),
    )


def _pending(
    session: Session, namespace: str, source_id: str | None
) -> PollJob | None:
    """
    Read the pending job of a namespace and registration.

    :param session: Unit-of-work session.
    :param namespace: Namespace id.
    :param source_id: Registration id, ``None`` for the whole namespace.
    :returns: The pending job, if any.
    """
    stmt = select(JOB).where(
        JOB.c.namespace == namespace,
        JOB.c.source_id.is_not_distinct_from(source_id),
        JOB.c.state == _PENDING,
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else _job(row)


def _insert(session: Session, request: PollJobRequest) -> PollJob | None:
    """
    Insert a pending job unless one of the same scope is pending.

    :param session: Unit-of-work session.
    :param request: The request.
    :returns: The new job, ``None`` on a conflict.
    """
    display = request.requested_by_display
    stmt = (
        insert(JOB)
        .values(
            namespace=request.namespace,
            source_id=request.source_id,
            trigger=request.trigger.value,
            requested_by=None if display is None else {"display": display},
        )
        .on_conflict_do_nothing(
            index_elements=["namespace", "source_id"],
            index_where=text("state = 'pending'"),
        )
        .returning(*JOB.c)
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else _job(row)


def _covering(session: Session, request: PollJobRequest) -> PollJob | None:
    """
    Find or insert the pending job that serves a request.

    :param session: Unit-of-work session.
    :param request: The request.
    :returns: The job; ``None`` if runners claimed every conflicting
        pending job before it could be read.
    """
    if request.source_id is not None:
        whole = _pending(session, request.namespace, None)
        if whole is not None:
            return whole
    inserted = _insert(session, request)
    if inserted is not None:
        return inserted
    return _pending(session, request.namespace, request.source_id)


def enqueue_poll_job(session: Session, request: PollJobRequest) -> PollJob:
    """
    Add a pending job, or return the pending job that covers it.

    :param session: Unit-of-work session.
    :param request: The request.
    :returns: The new or the covering pending job.
    :raises RuntimeError: If runners claimed the conflicting pending
        job :data:`_ENQUEUE_ATTEMPTS` times in a row.
    """
    session.execute(select(func.pg_notify(POLL_JOB_CHANNEL, request.namespace)))
    for _ in range(_ENQUEUE_ATTEMPTS):
        job = _covering(session, request)
        if job is not None:
            return job
    raise RuntimeError(
        f"could not enqueue a poll job for namespace {request.namespace!r}"
    )


def _claim(
    session: Session, condition: ColumnElement[bool], runner_id: str
) -> PollJob | None:
    """
    Mark the pending job selected by *condition* as running.

    :param session: Unit-of-work session.
    :param condition: ``WHERE`` condition on ``poll_job.id``.
    :param runner_id: The claimer's instance id.
    :returns: The claimed job, if any.
    """
    stmt = (
        update(JOB)
        .where(condition, JOB.c.state == _PENDING)
        .values(
            state=_RUNNING,
            started_at=func.clock_timestamp(),
            runner_id=runner_id,
        )
        .returning(*JOB.c)
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else _job(row)


def claim_next_poll_job(
    session: Session, namespace: str, runner_id: str
) -> PollJob | None:
    """
    Claim the oldest pending job of a namespace, skipping locked ones.

    :param session: Unit-of-work session.
    :param namespace: The runner's namespace.
    :param runner_id: The runner's instance id.
    :returns: The claimed job, if any.
    """
    oldest = (
        select(JOB.c.id)
        .where(JOB.c.namespace == namespace, JOB.c.state == _PENDING)
        .order_by(JOB.c.requested_at, JOB.c.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    return _claim(session, JOB.c.id == oldest, runner_id)


def claim_poll_job(
    session: Session, job_id: uuid.UUID, runner_id: str
) -> PollJob | None:
    """
    Claim one pending job by id.

    :param session: Unit-of-work session.
    :param job_id: Job id.
    :param runner_id: The claimer's instance id.
    :returns: The claimed job; ``None`` if it is not pending.
    """
    return _claim(session, JOB.c.id == job_id, runner_id)


def finish_poll_job(
    session: Session,
    job_id: uuid.UUID,
    outcome: Sequence[JobOutcome],
    error: JobError | None,
) -> PollJob:
    """
    End a running job.

    :param session: Unit-of-work session.
    :param job_id: Job id.
    :param outcome: One entry per polled registration.
    :param error: Why it failed, ``None`` when it is done.
    :returns: The finished job.
    :raises LookupError: If the job is not running.
    """
    state = PollJobState.DONE if error is None else PollJobState.FAILED
    stmt = (
        update(JOB)
        .where(JOB.c.id == job_id, JOB.c.state == _RUNNING)
        .values(
            state=state.value,
            finished_at=func.clock_timestamp(),
            outcome=[item.to_json() for item in outcome],
            error=None if error is None else error.to_json(),
        )
        .returning(*JOB.c)
    )
    row = session.execute(stmt).mappings().first()
    if row is None:
        raise LookupError(f"poll job {job_id} is not running")
    return _job(row)


def hold_poll_job(session: Session, job_id: uuid.UUID, runner_id: str) -> bool:
    """
    Lock a running job's row if *runner_id* claimed it.

    :param session: Unit-of-work session; the lock lasts until it ends.
    :param job_id: Job id.
    :param runner_id: The claimer's instance id.
    :returns: Whether the job is running and claimed by *runner_id*.
    """
    stmt = (
        select(JOB.c.id)
        .where(
            JOB.c.id == job_id,
            JOB.c.state == _RUNNING,
            JOB.c.runner_id == runner_id,
        )
        .with_for_update()
    )
    return session.execute(stmt).first() is not None


def fail_running_poll_jobs(
    session: Session, namespace: str, error: JobError
) -> int:
    """
    Fail every running job of a namespace.

    :param session: Unit-of-work session.
    :param namespace: Namespace id.
    :param error: The error to record.
    :returns: How many jobs were failed.
    """
    result = session.execute(
        update(JOB)
        .where(JOB.c.namespace == namespace, JOB.c.state == _RUNNING)
        .values(
            state=PollJobState.FAILED.value,
            finished_at=func.clock_timestamp(),
            error=error.to_json(),
        )
        .returning(JOB.c.id)
    )
    return len(result.all())


def prune_poll_jobs(
    session: Session, namespace: str, older_than: datetime.timedelta
) -> int:
    """
    Delete the jobs of a namespace that finished before the retention.

    :param session: Unit-of-work session.
    :param namespace: Namespace id.
    :param older_than: Retention, against the database's ``now()``.
    :returns: How many jobs were deleted.
    """
    result = session.execute(
        delete(JOB)
        .where(
            JOB.c.namespace == namespace,
            JOB.c.state.in_(_FINISHED),
            JOB.c.finished_at < func.now() - older_than,
        )
        .returning(JOB.c.id)
    )
    return len(result.all())


def get_poll_job(
    session: Session, job_id: uuid.UUID, visibility: Visibility
) -> PollJob | None:
    """
    Fetch one visible job.

    :param session: Unit-of-work session.
    :param job_id: Job id.
    :param visibility: What the caller may see.
    :returns: The job, or ``None`` (also when it is hidden).
    """
    stmt = select(JOB).where(
        JOB.c.id == job_id, fully_visible(JOB.c.namespace, visibility)
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else _job(row)


def list_poll_jobs(
    session: Session, per_namespace: int, visibility: Visibility
) -> list[PollJob]:
    """
    List the newest jobs of each visible namespace.

    :param session: Unit-of-work session.
    :param per_namespace: How many jobs per namespace, at most.
    :param visibility: What the caller may see.
    :returns: The jobs, by namespace, newest first in each.
    """
    rank = (
        func.row_number()
        .over(
            partition_by=JOB.c.namespace,
            order_by=(JOB.c.requested_at.desc(), JOB.c.id.desc()),
        )
        .label("rank")
    )
    ranked = (
        select(JOB, rank)
        .where(fully_visible(JOB.c.namespace, visibility))
        .subquery()
    )
    stmt = (
        select(ranked)
        .where(ranked.c.rank <= per_namespace)
        .order_by(
            ranked.c.namespace,
            ranked.c.requested_at.desc(),
            ranked.c.id.desc(),
        )
    )
    return [_job(row) for row in session.execute(stmt).mappings()]
