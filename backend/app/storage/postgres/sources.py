"""
Source and push-delivery queries of the PostgreSQL store.

Sources, jobs and runners are tables of the ``purveyor`` library. Its own
service lists them for managers only; the catalog also shows readers
whether a source is up to date, so this module reads the tables directly.
"""

import datetime
import uuid
from collections.abc import Collection as Some
from typing import Any

from purveyor.sources.models import Source
from purveyor.spaces.models import Space
from purveyor.sync.models import Collection, Job, JobState
from sqlalchemy import ColumnElement, Label, Table, func, select, update
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from app.domain.visibility import Visibility
from app.storage.port import (
    JsonObject,
    PushTarget,
    SourceState,
    SyncActivity,
    SyncStatus,
)
from app.storage.postgres.models import PushDeliveryRow, PushTokenRow
from app.storage.postgres.visibility_sql import fully_visible

_DELIVERY: Table = PushDeliveryRow.__table__  # type: ignore[assignment]

_FINISHED = (JobState.SUCCEEDED, JobState.FAILED)


def source_name(source_id: ColumnElement[uuid.UUID]) -> Label[Any]:
    """
    Select the name of the source a row comes from.

    :param source_id: The row's reference to its source.
    :returns: The name, as ``source``.
    """
    return (
        select(Source.name)
        .where(Source.id == source_id)
        .scalar_subquery()
        .label("source")
    )


def _newest_jobs(
    session: Session, ids: Some[uuid.UUID], states: Some[JobState]
) -> dict[uuid.UUID, Job]:
    """
    Fetch the newest job of each source that is in one of some states.

    :param session: Unit-of-work session.
    :param ids: Ids of the sources.
    :param states: The accepted states.
    :returns: Job by source id.
    """
    jobs = session.scalars(
        select(Job)
        .ext(distinct_on(Job.source_id))
        .where(Job.source_id.in_(ids), Job.state.in_(states))
        .order_by(Job.source_id, Job.created_at.desc(), Job.id)
    )
    return {job.source_id: job for job in jobs}


def _status(job: Job | None) -> SyncStatus:
    """
    Sum up the latest finished job of a source.

    :param job: The job, if any has finished.
    :returns: The status.
    """
    if job is None:
        return SyncStatus.NEVER
    if job.state == JobState.FAILED:
        return SyncStatus.FAILED
    return SyncStatus.PARTIAL if job.problems else SyncStatus.OK


def _states(
    session: Session, visibility: Visibility, *only: ColumnElement[bool]
) -> list[SourceState]:
    """
    Read visible sources with their jobs.

    :param session: Unit-of-work session.
    :param visibility: What the caller may see.
    :param only: Further conditions.
    :returns: The sources by space and position.
    """
    rows = session.execute(
        select(Source, Space.slug)
        .join(Space, Space.id == Source.space_id)
        .where(fully_visible(Space.slug, visibility), *only)
        .order_by(Space.slug, Source.position)
    ).all()
    ids = [source.id for source, _slug in rows]
    ended = _newest_jobs(session, ids, _FINISHED)
    good = _newest_jobs(session, ids, (JobState.SUCCEEDED,))
    running = _newest_jobs(session, ids, (JobState.RUNNING,))
    queued = _newest_jobs(session, ids, (JobState.QUEUED,))
    return [
        _state(
            source,
            slug,
            ended=ended.get(source.id),
            good=good.get(source.id),
            active=running.get(source.id) or queued.get(source.id),
        )
        for source, slug in rows
    ]


def _state(
    source: Source,
    space: str,
    *,
    ended: Job | None,
    good: Job | None,
    active: Job | None,
) -> SourceState:
    """
    Describe one source.

    :param source: The source.
    :param space: Short name of its space.
    :param ended: Its latest finished job.
    :param good: Its latest job that succeeded.
    :param active: Its running job, else its waiting one.
    :returns: The state.
    """
    waiting = active is not None and active.state == JobState.QUEUED
    return SourceState(
        id=source.id,
        space=space,
        name=source.name,
        adapter=source.adapter,
        settings=source.settings,
        interval=datetime.timedelta(seconds=source.interval_seconds),
        activity=SyncActivity(active.state) if active else SyncActivity.IDLE,
        waiting_since=active.created_at if active and waiting else None,
        last_attempt_at=ended.finished_at if ended else None,
        last_success_at=good.finished_at if good else None,
        last_status=_status(ended),
        problems=tuple(ended.problems) if ended else (),
    )


def list_sources(session: Session, visibility: Visibility) -> list[SourceState]:
    """
    List the visible sources.

    :param session: Unit-of-work session.
    :param visibility: What the caller may see.
    :returns: The sources by space and position.
    """
    return _states(session, visibility)


def get_source(
    session: Session, source_id: uuid.UUID, visibility: Visibility
) -> SourceState | None:
    """
    Fetch one visible source.

    :param session: Unit-of-work session.
    :param source_id: Id of the source.
    :param visibility: What the caller may see.
    :returns: The source, or ``None``.
    """
    return next(
        iter(_states(session, visibility, Source.id == source_id)), None
    )


def oldest_waiting_sync(session: Session) -> datetime.datetime | None:
    """
    Tell since when a sync has been waiting for a runner.

    A waiting job behind a running one of the same source doesn't count.

    :param session: Unit-of-work session.
    :returns: The time, or ``None``.
    """
    running = select(Job.source_id).where(Job.state == JobState.RUNNING)
    return session.scalar(
        select(func.min(Job.created_at)).where(
            Job.state == JobState.QUEUED, Job.source_id.not_in(running)
        )
    )


def find_push_target(session: Session, token_hash: str) -> PushTarget | None:
    """
    Find the source a push token belongs to, and note its use.

    The source cannot be removed before the transaction ends.

    :param session: Unit-of-work session.
    :param token_hash: Hash of the token.
    :returns: The source, or ``None``.
    """
    token = PushTokenRow.token_hash == token_hash
    found = session.execute(
        select(Source, Space.slug)
        .join(Space, Space.id == Source.space_id)
        .join(PushTokenRow, PushTokenRow.source_id == Source.id)
        .where(token)
        .with_for_update(of=Source, read=True, key_share=True)
    ).one_or_none()
    if found is None:
        return None
    source, slug = found
    session.execute(
        update(PushTokenRow).where(token).values(last_used_at=func.now())
    )
    projects = select(Collection.name).where(
        Collection.source_id == source.id, Collection.job_id.is_(None)
    )
    return PushTarget(
        id=source.id,
        space=slug,
        name=source.name,
        adapter=source.adapter,
        settings=source.settings,
        projects=frozenset(session.scalars(projects)),
    )


def find_delivery(
    session: Session, source_id: uuid.UUID, delivery_id: str
) -> JsonObject | None:
    """
    Find the answer to an earlier push.

    :param session: Unit-of-work session.
    :param source_id: Id of the source.
    :param delivery_id: The delivery id.
    :returns: The answer, or ``None``.
    """
    return session.scalar(
        select(_DELIVERY.c.result).where(
            _DELIVERY.c.source_id == source_id,
            _DELIVERY.c.delivery_id == delivery_id,
        )
    )


def put_delivery(
    session: Session, source_id: uuid.UUID, delivery_id: str, result: JsonObject
) -> None:
    """
    Keep the answer to an accepted push.

    :param session: Unit-of-work session.
    :param source_id: Id of the source.
    :param delivery_id: The delivery id.
    :param result: The answer.
    """
    session.execute(
        insert(_DELIVERY).values(
            source_id=source_id, delivery_id=delivery_id, result=dict(result)
        )
    )
