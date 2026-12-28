"""
Queries of a sync over the published rows of the PostgreSQL store.

What a sync needs to decide what changed: the published files of a source
with their hashes, where given UUIDs of a space are published, and
deleting published rows whose file is gone. A delete is guarded by the
row's expected location, so a row that moved meanwhile is left alone.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import delete, select, tuple_
from sqlalchemy.orm import Session

from app.domain.visibility import Visibility
from app.storage.port import ChangeTokenEntry
from app.storage.postgres.records import PUBLISHED, RECORD
from app.storage.postgres.visibility_sql import rows_visible

_ENTRY_COLUMNS = (
    RECORD.c.space,
    RECORD.c.adr_uuid,
    RECORD.c.source_id,
    RECORD.c.project,
    RECORD.c.path,
    RECORD.c.change_token,
    RECORD.c.digest,
)


def list_change_tokens(
    session: Session, source_id: uuid.UUID
) -> list[ChangeTokenEntry]:
    """
    List the published files of a source with their hashes.

    :param session: Unit-of-work session.
    :param source_id: Id of the source.
    :returns: Entries ordered by project and path.
    """
    stmt = (
        select(*_ENTRY_COLUMNS)
        .where(PUBLISHED, RECORD.c.source_id == source_id)
        .order_by(RECORD.c.project, RECORD.c.path)
    )
    return [ChangeTokenEntry(**row) for row in session.execute(stmt).mappings()]


def list_published_entries(
    session: Session,
    space: str,
    uuids: Collection[uuid.UUID],
    visibility: Visibility,
) -> list[ChangeTokenEntry]:
    """
    List where the published rows of some UUIDs of a space live.

    :param session: Unit-of-work session.
    :param space: The space.
    :param uuids: ADR UUIDs; empty means no query.
    :param visibility: What the caller may see.
    :returns: One entry per UUID with a visible published row in
        *space*.
    """
    if not uuids or not visibility.can_read(space):
        return []
    stmt = select(*_ENTRY_COLUMNS).where(
        PUBLISHED,
        RECORD.c.space == space,
        RECORD.c.adr_uuid.in_(list(uuids)),
        rows_visible(RECORD, visibility),
    )
    return [ChangeTokenEntry(**row) for row in session.execute(stmt).mappings()]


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
        (e.space, e.adr_uuid, e.source_id, e.project, e.path) for e in entries
    ]
    stmt = (
        delete(RECORD)
        .where(
            PUBLISHED,
            tuple_(
                RECORD.c.space,
                RECORD.c.adr_uuid,
                RECORD.c.source_id,
                RECORD.c.project,
                RECORD.c.path,
            ).in_(keys),
        )
        .returning(RECORD.c.adr_uuid)
    )
    return len(session.execute(stmt).all())
