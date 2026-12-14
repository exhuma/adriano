"""
Ingest-sync queries over the published rows of the PostgreSQL store.

What the poller needs to decide what changed: the published files of a
registration with their change tokens, where given UUIDs of a namespace
are published, rewriting a change token in place, and deleting
published rows that vanished from the source. Every write is guarded
by the row's expected location, so a row that moved meanwhile is left
alone. These queries serve the poll of one registration; only
:func:`list_published_entries` spans a namespace, so it applies the
poller's (internal) visibility.

Public API: :func:`list_change_tokens`, :func:`list_published_entries`,
:func:`set_change_token`, :func:`delete_published`.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import ColumnElement, and_, delete, func, select, tuple_, update
from sqlalchemy.orm import Session

from app.domain.visibility import Visibility
from app.storage.port import ChangeTokenEntry
from app.storage.postgres.records import PUBLISHED, RECORD
from app.storage.postgres.visibility_sql import rows_visible

_ENTRY_COLUMNS = (
    RECORD.c.namespace,
    RECORD.c.adr_uuid,
    RECORD.c.source_id,
    RECORD.c.project,
    RECORD.c.path,
    RECORD.c.change_token,
    RECORD.c.digest,
)


def list_change_tokens(
    session: Session, source_id: str, project: str | None
) -> list[ChangeTokenEntry]:
    """
    List the published files of a registration with their tokens.

    :param session: Unit-of-work session.
    :param source_id: Registration id.
    :param project: Restrict to one project, or ``None``.
    :returns: Entries ordered by project and path.
    """
    stmt = select(*_ENTRY_COLUMNS).where(
        PUBLISHED, RECORD.c.source_id == source_id
    )
    if project is not None:
        stmt = stmt.where(RECORD.c.project == project)
    rows = session.execute(stmt.order_by(RECORD.c.project, RECORD.c.path))
    return [ChangeTokenEntry(**row) for row in rows.mappings()]


def list_published_entries(
    session: Session,
    namespace: str,
    uuids: Collection[uuid.UUID],
    visibility: Visibility,
) -> list[ChangeTokenEntry]:
    """
    List where the published rows of some UUIDs of a namespace live.

    :param session: Unit-of-work session.
    :param namespace: The namespace.
    :param uuids: ADR UUIDs; empty means no query.
    :param visibility: What the caller may see.
    :returns: One entry per UUID with a visible published row in
        *namespace*.
    """
    if not uuids or not visibility.can_read(namespace):
        return []
    stmt = select(*_ENTRY_COLUMNS).where(
        PUBLISHED,
        RECORD.c.namespace == namespace,
        RECORD.c.adr_uuid.in_(list(uuids)),
        rows_visible(RECORD, visibility),
    )
    return [ChangeTokenEntry(**row) for row in session.execute(stmt).mappings()]


def _at_location(entry: ChangeTokenEntry) -> ColumnElement[bool]:
    """
    Match the published row of an entry at the entry's location.

    :param entry: Identity and expected location.
    :returns: The condition.
    """
    return and_(
        PUBLISHED,
        RECORD.c.namespace == entry.namespace,
        RECORD.c.adr_uuid == entry.adr_uuid,
        RECORD.c.source_id == entry.source_id,
        RECORD.c.project == entry.project,
        RECORD.c.path == entry.path,
    )


def set_change_token(
    session: Session, entry: ChangeTokenEntry, change_token: str | None
) -> bool:
    """
    Rewrite the change token of a published row still at its location.

    ``last_seen_at`` moves too, like any ingest write.

    :param session: Unit-of-work session.
    :param entry: Identity and expected location.
    :param change_token: The new token.
    :returns: ``True`` if a row was updated.
    """
    stmt = (
        update(RECORD)
        .where(_at_location(entry))
        .values(change_token=change_token, last_seen_at=func.now())
        .returning(RECORD.c.adr_uuid)
    )
    return session.execute(stmt).first() is not None


def delete_published(
    session: Session, entries: Collection[ChangeTokenEntry]
) -> int:
    """
    Delete published rows still at their expected locations.

    Candidates are never deleted here.

    :param session: Unit-of-work session.
    :param entries: Identities with their expected locations.
    :returns: Number of deleted rows.
    """
    if not entries:
        return 0
    keys = [
        (e.namespace, e.adr_uuid, e.source_id, e.project, e.path)
        for e in entries
    ]
    stmt = (
        delete(RECORD)
        .where(
            PUBLISHED,
            tuple_(
                RECORD.c.namespace,
                RECORD.c.adr_uuid,
                RECORD.c.source_id,
                RECORD.c.project,
                RECORD.c.path,
            ).in_(keys),
        )
        .returning(RECORD.c.adr_uuid)
    )
    return len(session.execute(stmt).all())
