"""
Ingest-runner queries of the PostgreSQL store.

One row per namespace (``ingest_runner``). A runner's writes match its
``instance_id``, so a runner that lost its lease never overwrites the
row of the runner that took over. Times are the database's ``now()``,
and whether a runner is alive is computed in SQL (``stopped_at IS NULL
AND heartbeat_at > now() - stale_after``), so the clocks of the web and
the runners never meet.

Reads return only rows of namespaces the caller sees fully
(:func:`~app.storage.postgres.visibility_sql.fully_visible`).

Public API: :func:`upsert_runner`, :func:`heartbeat_runner`,
:func:`set_next_poll`, :func:`stop_runner`, :func:`list_runners`.
"""

import datetime
import uuid

from sqlalchemy import (
    ColumnElement,
    RowMapping,
    Table,
    and_,
    func,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.visibility import Visibility
from app.storage.job_values import RunnerActivity, RunnerRecord, RunnerStart
from app.storage.postgres.models import IngestRunnerRow
from app.storage.postgres.visibility_sql import fully_visible

RUNNER: Table = IngestRunnerRow.__table__  # type: ignore[assignment]


def _runner(row: RowMapping) -> RunnerRecord:
    """
    Convert an ``ingest_runner`` row with its ``alive`` column.

    :param row: The row.
    :returns: The record.
    """
    return RunnerRecord(
        namespace=row["namespace"],
        instance_id=row["instance_id"],
        version=row["version"],
        poll_interval_minutes=row["poll_interval_minutes"],
        started_at=row["started_at"],
        heartbeat_at=row["heartbeat_at"],
        stopped_at=row["stopped_at"],
        activity=RunnerActivity(row["activity"]),
        current_job_id=row["current_job_id"],
        next_poll_at=row["next_poll_at"],
        alive=row["alive"],
    )


def upsert_runner(session: Session, runner: RunnerStart) -> None:
    """
    Record that a runner started; replaces the namespace's row.

    :param session: Unit-of-work session.
    :param runner: The starting runner.
    """
    stmt = insert(RUNNER).values(
        namespace=runner.namespace,
        instance_id=runner.instance_id,
        version=runner.version,
        poll_interval_minutes=runner.poll_interval_minutes,
        started_at=func.now(),
        heartbeat_at=func.now(),
        stopped_at=None,
        activity=RunnerActivity.IDLE.value,
        current_job_id=None,
        next_poll_at=None,
    )
    replaced = {
        column.name: stmt.excluded[column.name]
        for column in RUNNER.c
        if column.name != "namespace"
    }
    session.execute(
        stmt.on_conflict_do_update(index_elements=["namespace"], set_=replaced)
    )


def _own_row(namespace: str, instance_id: str) -> ColumnElement[bool]:
    """
    Match a runner's own row while it runs.

    :param namespace: Its namespace.
    :param instance_id: Its process.
    :returns: The condition.
    """
    return and_(
        RUNNER.c.namespace == namespace,
        RUNNER.c.instance_id == instance_id,
        RUNNER.c.stopped_at.is_(None),
    )


def heartbeat_runner(
    session: Session,
    namespace: str,
    instance_id: str,
    activity: RunnerActivity,
    job_id: uuid.UUID | None,
) -> bool:
    """
    Record a heartbeat of a running runner.

    :param session: Unit-of-work session.
    :param namespace: Its namespace.
    :param instance_id: Its process.
    :param activity: What it is doing.
    :param job_id: The job it runs, if any.
    :returns: Whether the row was this runner's and not stopped.
    """
    result = session.execute(
        update(RUNNER)
        .where(_own_row(namespace, instance_id))
        .values(
            heartbeat_at=func.now(),
            activity=activity.value,
            current_job_id=job_id,
        )
        .returning(RUNNER.c.namespace)
    )
    return result.first() is not None


def set_next_poll(
    session: Session,
    namespace: str,
    instance_id: str,
    at: datetime.datetime | None,
) -> None:
    """
    Record when the runner's next scheduled poll is due.

    :param session: Unit-of-work session.
    :param namespace: Its namespace.
    :param instance_id: Its process.
    :param at: The time, ``None`` without a schedule.
    """
    session.execute(
        update(RUNNER)
        .where(_own_row(namespace, instance_id))
        .values(next_poll_at=at)
    )


def stop_runner(session: Session, namespace: str, instance_id: str) -> None:
    """
    Record that a runner stopped.

    :param session: Unit-of-work session.
    :param namespace: Its namespace.
    :param instance_id: Its process.
    """
    session.execute(
        update(RUNNER)
        .where(_own_row(namespace, instance_id))
        .values(
            stopped_at=func.now(),
            activity=RunnerActivity.IDLE.value,
            current_job_id=None,
            next_poll_at=None,
        )
    )


def list_runners(
    session: Session, stale_after: datetime.timedelta, visibility: Visibility
) -> list[RunnerRecord]:
    """
    List the runner rows of the visible namespaces.

    :param session: Unit-of-work session.
    :param stale_after: Heartbeat age, by the database clock, after
        which a runner is not alive.
    :param visibility: What the caller may see.
    :returns: The rows, by namespace.
    """
    alive = and_(
        RUNNER.c.stopped_at.is_(None),
        RUNNER.c.heartbeat_at > func.now() - stale_after,
    ).label("alive")
    stmt = (
        select(RUNNER, alive)
        .where(fully_visible(RUNNER.c.namespace, visibility))
        .order_by(RUNNER.c.namespace)
    )
    return [_runner(row) for row in session.execute(stmt).mappings()]
