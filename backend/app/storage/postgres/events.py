"""
Decision queries of the PostgreSQL store.

Decision uniqueness per (space, ADR UUID, digest) is enforced by
``uq_decision_event_space_uuid_digest``; inserts use ``ON CONFLICT DO
NOTHING`` so a conflict (including a concurrent one) is reported as a
domain error without aborting the surrounding transaction.

Decisions are read from the spaces the caller sees fully and, for
published text only, from those it sees at the published level
(:func:`~app.storage.postgres.visibility_sql.decisions_visible`). At
the published level the outcome is public, but who decided and why is
not (ADR 0028): only the columns of :data:`PUBLIC_COLUMNS` are read
as stored, and every other one, the reviewer, the comment and the
provenance among them, is **redacted in SQL**, like hidden linkers
(:mod:`app.storage.postgres.record_listings`). A ``CASE`` on the
space being seen fully
(:func:`~app.storage.postgres.visibility_sql.shown_if`) replaces them
with ``NULL``, so their values never leave the database, and a column
added to ``decision_event`` later is redacted until it is listed there.
"""

from collections.abc import Collection
from typing import Any

from psycopg.errors import ForeignKeyViolation
from sqlalchemy import (
    ColumnElement,
    Select,
    Table,
    func,
    select,
    tuple_,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.errors import DecisionExistsError, UnknownOrHiddenError
from app.storage.port import (
    DecisionEvent,
    NewDecision,
)
from app.storage.postgres import convert
from app.storage.postgres.models import DecisionEventRow
from app.storage.postgres.visibility_sql import (
    decisions_visible,
    fully_visible,
    shown_if,
)

DECISION: Table = DecisionEventRow.__table__  # type: ignore[assignment]

#: Columns of a decision that every caller who sees it may read: which
#: content of which ADR, the outcome and when.
#: Every other column is ``NULL`` unless the caller sees the decision's
#: space fully.
PUBLIC_COLUMNS = frozenset(
    {
        "id",
        "space",
        "adr_uuid",
        "digest",
        "action",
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
    :raises DecisionExistsError: If (space, UUID, digest) is
        decided.
    :raises UnknownOrHiddenError: ``record_not_found`` if the space has
        been deleted meanwhile.
    """
    stmt = (
        insert(DECISION)
        .values(
            space=decision.space,
            adr_uuid=decision.adr_uuid,
            digest=decision.digest,
            action=decision.action.value,
            actor_id=decision.actor_id,
            actor_display=decision.actor_display,
            actor_email=decision.actor_email,
            comment=decision.comment,
            provenance=dict(decision.provenance),
            created_at=func.clock_timestamp(),
        )
        .on_conflict_do_nothing(
            constraint="uq_decision_event_space_uuid_digest"
        )
        .returning(*DECISION.c)
    )
    try:
        row = session.execute(stmt).mappings().first()
    except IntegrityError as exc:
        if not isinstance(exc.orig, ForeignKeyViolation):
            raise
        raise UnknownOrHiddenError(
            f"record {decision.adr_id} not found", code="record_not_found"
        ) from exc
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
        outside the spaces seen fully; ordered oldest first (ties
        by id).
    """
    full = fully_visible(DECISION.c.space, visibility)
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
        DECISION.c.space == adr.space,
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
    if not ids or not visibility.spaces:
        return []
    key = tuple_(DECISION.c.space, DECISION.c.adr_uuid)
    stmt = _decisions(visibility).where(
        key.in_([(adr.space, adr.uuid) for adr in ids])
    )
    rows = session.execute(stmt).mappings()
    return [convert.decision_event(row) for row in rows]
