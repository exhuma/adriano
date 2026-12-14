"""
Decision-event and intake-run queries of the PostgreSQL store.

Decision uniqueness per (namespace, ADR UUID, digest) is enforced by
``uq_decision_event_ns_uuid_digest``; inserts use ``ON CONFLICT DO
NOTHING`` so a conflict (including a concurrent one) is reported as a
domain error without aborting the surrounding transaction.

Decisions are read from the namespaces the caller sees fully and from
the published ADRs of those it sees at the published level
(:func:`~app.storage.postgres.visibility_sql.decisions_visible`). At
the published level the outcome is public, but who decided and why is
not (ADR 0028): only the columns of :data:`PUBLIC_COLUMNS` are read
as stored, and every other one, the reviewer, the comment and the
provenance among them, is **redacted in SQL**, like hidden linkers
(:mod:`app.storage.postgres.record_listings`). A ``CASE`` on the
namespace being seen fully
(:func:`~app.storage.postgres.visibility_sql.shown_if`) replaces them
with ``NULL``, so their values never leave the database, and a column
added to ``decision_event`` later is redacted until it is listed there.
Intake runs are write-side bookkeeping of one registration and not
filtered.

Public API: :data:`PUBLIC_COLUMNS`, :func:`append_decision`,
:func:`list_decisions`, :func:`list_decisions_for`,
:func:`start_intake_run`, :func:`finish_intake_run`,
:func:`find_intake_run`.
"""

import uuid
from collections.abc import Collection
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    Table,
    func,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.frontmatter import JsonValue
from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.errors import DecisionExistsError, DeliveryExistsError
from app.storage.port import (
    DecisionEvent,
    IntakeKind,
    IntakeRun,
    IntakeStatus,
    NewDecision,
)
from app.storage.postgres import convert
from app.storage.postgres.models import DecisionEventRow, IntakeRunRow
from app.storage.postgres.visibility_sql import (
    decisions_visible,
    fully_visible,
    shown_if,
)

DECISION: Table = DecisionEventRow.__table__  # type: ignore[assignment]
INTAKE: Table = IntakeRunRow.__table__  # type: ignore[assignment]

#: Columns of a decision that every caller who sees it may read: which
#: content of which ADR, the outcome, the policy applied and when. The
#: approval state needs the id, digest, action and time, the grouping
#: per ADR the namespace and UUID, and the history shows the policy.
#: Every other column is ``NULL`` unless the caller sees the decision's
#: namespace fully.
PUBLIC_COLUMNS = frozenset(
    {
        "id",
        "namespace",
        "adr_uuid",
        "digest",
        "action",
        "policy_id",
        "policy_version",
        "created_at",
    }
)


def append_decision(session: Session, decision: NewDecision) -> DecisionEvent:
    """
    Append a decision event.

    ``created_at`` is the server's ``clock_timestamp()`` so events keep
    their real order even within one transaction.

    :param session: Unit-of-work session.
    :param decision: The decision.
    :returns: The stored event.
    :raises DecisionExistsError: If (namespace, UUID, digest) is
        decided.
    """
    stmt = (
        insert(DECISION)
        .values(
            namespace=decision.namespace,
            adr_uuid=decision.adr_uuid,
            digest=decision.digest,
            action=decision.action.value,
            actor_issuer=decision.actor_issuer,
            actor_subject=decision.actor_subject,
            actor_display=decision.actor_display,
            actor_email=decision.actor_email,
            comment=decision.comment,
            policy_id=decision.policy_id,
            policy_version=decision.policy_version,
            provenance=dict(decision.provenance),
            created_at=func.clock_timestamp(),
        )
        .on_conflict_do_nothing(constraint="uq_decision_event_ns_uuid_digest")
        .returning(*DECISION.c)
    )
    row = session.execute(stmt).mappings().first()
    if row is None:
        raise DecisionExistsError(
            f"{decision.adr_id} already has a decision for {decision.digest}"
        )
    return convert.decision_event(row)


def _decisions(visibility: Visibility) -> Select[tuple[object, ...]]:
    """
    Select the decisions the caller may see, redacted where needed.

    :param visibility: What the caller may see.
    :returns: The statement over every column of ``decision_event``,
        each one not in :data:`PUBLIC_COLUMNS` replaced by ``NULL``
        outside the namespaces seen fully; ordered oldest first (ties
        by id).
    """
    full = fully_visible(DECISION.c.namespace, visibility)
    columns: list[ColumnElement[Any]] = [
        column if column.name in PUBLIC_COLUMNS else shown_if(full, column)
        for column in DECISION.c
    ]
    return (
        select(*columns)
        .where(decisions_visible(DECISION, visibility))
        .order_by(DECISION.c.created_at, DECISION.c.id)
    )


def list_decisions(
    session: Session, adr: AdrId, visibility: Visibility
) -> list[DecisionEvent]:
    """
    List all decision events of an ADR.

    :param session: Unit-of-work session.
    :param adr: The ADR's identity.
    :param visibility: What the caller may see; at the published level
        the events come redacted (module docstring).
    :returns: Events, oldest first (ties by id).
    """
    stmt = _decisions(visibility).where(
        DECISION.c.namespace == adr.namespace,
        DECISION.c.adr_uuid == adr.uuid,
    )
    rows = session.execute(stmt).mappings()
    return [convert.decision_event(row) for row in rows]


def list_decisions_for(
    session: Session, ids: Collection[AdrId], visibility: Visibility
) -> list[DecisionEvent]:
    """
    List the decision events of several ADRs in one query.

    :param session: Unit-of-work session.
    :param ids: ADR identities; empty means no query.
    :param visibility: What the caller may see; at the published level
        the events come redacted (module docstring). Nothing visible
        means no query.
    :returns: Events of the visible ones, oldest first (ties by id).
    """
    if not ids or not visibility.namespaces:
        return []
    key = tuple_(DECISION.c.namespace, DECISION.c.adr_uuid)
    stmt = _decisions(visibility).where(
        key.in_([(adr.namespace, adr.uuid) for adr in ids])
    )
    rows = session.execute(stmt).mappings()
    return [convert.decision_event(row) for row in rows]


def start_intake_run(
    session: Session,
    source_id: str,
    kind: IntakeKind,
    identity: JsonValue,
    delivery_id: str | None,
) -> IntakeRun:
    """
    Record the start of an intake run.

    ``started_at`` uses ``clock_timestamp()`` so runs inside a long unit
    of work get real times.

    :param session: Unit-of-work session.
    :param source_id: Registration id as requested.
    :param kind: Poll or push.
    :param identity: Who triggered the run.
    :param delivery_id: Push delivery id, if any.
    :returns: The running run.
    :raises DeliveryExistsError: If the delivery id was used before.
    """
    stmt = (
        insert(INTAKE)
        .values(
            source_id=source_id,
            kind=kind.value,
            identity=identity,
            delivery_id=delivery_id,
            started_at=func.clock_timestamp(),
            status=IntakeStatus.RUNNING.value,
        )
        .on_conflict_do_nothing(
            index_elements=["source_id", "delivery_id"],
            index_where=text("delivery_id IS NOT NULL"),
        )
        .returning(*INTAKE.c)
    )
    row = session.execute(stmt).mappings().first()
    if row is None:
        raise DeliveryExistsError(
            f"delivery {delivery_id!r} for {source_id!r} was already received"
        )
    return convert.intake_run(row)


def finish_intake_run(
    session: Session,
    run_id: uuid.UUID,
    status: IntakeStatus,
    counts: JsonValue,
    errors: JsonValue,
) -> IntakeRun:
    """
    Record the end of an intake run.

    :param session: Unit-of-work session.
    :param run_id: Run id.
    :param status: Final status.
    :param counts: Outcome counters.
    :param errors: Error details.
    :returns: The finished run.
    :raises LookupError: If the run does not exist.
    """
    stmt = (
        update(INTAKE)
        .where(INTAKE.c.id == run_id)
        .values(
            status=status.value,
            counts=counts,
            errors=errors,
            finished_at=func.clock_timestamp(),
        )
        .returning(*INTAKE.c)
    )
    row = session.execute(stmt).mappings().first()
    if row is None:
        raise LookupError(f"unknown intake run {run_id}")
    return convert.intake_run(row)


def find_intake_run(
    session: Session, source_id: str, delivery_id: str
) -> IntakeRun | None:
    """
    Find the run of an earlier push delivery.

    :param session: Unit-of-work session.
    :param source_id: Registration id.
    :param delivery_id: Push delivery id.
    :returns: The run, or ``None``.
    """
    stmt = select(INTAKE).where(
        INTAKE.c.source_id == source_id,
        INTAKE.c.delivery_id == delivery_id,
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else convert.intake_run(row)
