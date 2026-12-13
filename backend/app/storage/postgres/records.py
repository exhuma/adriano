"""
Record and revision queries of the PostgreSQL store.

A record row is keyed by its ADR, namespace and UUID: the published row
by ``(namespace, adr_uuid)`` (partial unique index
``uq_record_published_uuid``), a candidate by ``(namespace, adr_uuid,
ref)`` (the primary key ``(namespace, adr_uuid, kind, ref)``). Upserts
use ``INSERT ... ON CONFLICT`` against those. The same UUID in two
namespaces is two ADRs and never conflicts. The search vector is
maintained by a database trigger, so it is never written here.

The ingest-sync queries live in :mod:`app.storage.postgres.record_sync`,
the listing queries in :mod:`app.storage.postgres.record_listings`.
Reads add :func:`~app.storage.postgres.visibility_sql.rows_visible` to
their ``WHERE``.

Public API: :data:`RECORD`, :data:`REVISION`, :data:`PUBLISHED`,
:func:`is_adr`, :func:`put_revision`, :func:`get_revision`,
:func:`upsert_record`, :func:`create_candidate`, :func:`get_record`,
:func:`list_records`.
"""

from typing import Any

from sqlalchemy import (
    ColumnElement,
    Table,
    TextClause,
    and_,
    case,
    func,
    literal_column,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import Insert, insert
from sqlalchemy.orm import Session

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.errors import CandidateExistsError
from app.storage.port import (
    RecordState,
    RecordWrite,
    Revision,
    StoredRecord,
    UpsertResult,
)
from app.storage.postgres import convert
from app.storage.postgres.models import RecordRow, RevisionRow
from app.storage.postgres.visibility_sql import rows_visible

RECORD: Table = RecordRow.__table__  # type: ignore[assignment]
REVISION: Table = RevisionRow.__table__  # type: ignore[assignment]

#: Conflict target columns and index predicate per state. The predicate
#: of the published key must be a SQL literal identical to the partial
#: index definition so PostgreSQL can infer the index.
_CONFLICT_KEYS: dict[RecordState, tuple[tuple[str, ...], TextClause | None]] = {
    RecordState.PUBLISHED: (
        ("namespace", "adr_uuid"),
        text("kind = 'published'"),
    ),
    RecordState.CANDIDATE: (("namespace", "adr_uuid", "kind", "ref"), None),
}

_LOCATION = ("source_id", "project", "path")

#: Condition selecting published rows.
PUBLISHED = RECORD.c.kind == RecordState.PUBLISHED.value


def put_revision(session: Session, digest: str, content: str) -> bool:
    """
    Store a snapshot unless it exists.

    :param session: Unit-of-work session.
    :param digest: Digest string.
    :param content: Canonical text.
    :returns: ``True`` if newly stored.
    """
    stmt = (
        insert(REVISION)
        .values(digest=digest, content=content)
        .on_conflict_do_nothing(index_elements=["digest"])
        .returning(REVISION.c.digest)
    )
    return session.execute(stmt).first() is not None


def get_revision(session: Session, digest: str) -> Revision | None:
    """
    Fetch a snapshot.

    :param session: Unit-of-work session.
    :param digest: Digest string.
    :returns: The snapshot, or ``None``.
    """
    row = (
        session.execute(select(REVISION).where(REVISION.c.digest == digest))
        .mappings()
        .first()
    )
    return None if row is None else convert.revision(row)


def is_adr(adr: AdrId) -> ColumnElement[bool]:
    """
    Match the rows of one ADR.

    :param adr: The ADR's identity.
    :returns: The condition on ``record``.
    """
    return and_(
        RECORD.c.namespace == adr.namespace, RECORD.c.adr_uuid == adr.uuid
    )


def _key_condition(
    adr: AdrId, kind: RecordState, ref: str | None
) -> ColumnElement[bool]:
    """
    Build the WHERE clause that finds one row by its key.

    :param adr: The ADR's identity.
    :param kind: Published or candidate.
    :param ref: The candidate's ref (ignored for the published row).
    :returns: The condition.
    """
    conditions = [is_adr(adr), RECORD.c.kind == kind.value]
    if kind is RecordState.CANDIDATE:
        conditions.append(RECORD.c.ref == ref)
    return and_(*conditions)


def _upsert_set(stmt: Insert, values: dict[str, Any]) -> dict[str, Any]:
    """
    Build the ``ON CONFLICT DO UPDATE SET`` clause.

    ``previous_digest`` and ``updated_at`` only move when the digest
    changes; ``first_seen_at`` is kept.

    :param stmt: The insert statement.
    :param values: Inserted column values.
    :returns: Column name -> expression.
    """
    excluded = stmt.excluded
    changed = RECORD.c.digest.is_distinct_from(excluded.digest)
    result: dict[str, Any] = {name: excluded[name] for name in values}
    result["previous_digest"] = case(
        (changed, RECORD.c.digest), else_=RECORD.c.previous_digest
    )
    result["updated_at"] = case(
        (changed, func.now()), else_=RECORD.c.updated_at
    )
    result["last_seen_at"] = func.now()
    return result


def upsert_record(
    session: Session, record: RecordWrite, kind: RecordState
) -> UpsertResult:
    """
    Insert or replace a published or candidate row.

    :param session: Unit-of-work session.
    :param record: Row content.
    :param kind: Published or candidate.
    :returns: The outcome.
    """
    old = (
        session.execute(
            select(RECORD.c.digest, *(RECORD.c[name] for name in _LOCATION))
            .where(_key_condition(record.id, kind, record.ref))
            .with_for_update()
        )
        .mappings()
        .first()
    )
    columns, predicate = _CONFLICT_KEYS[kind]
    values = convert.record_values(record, kind)
    stmt = insert(RECORD).values(values)
    stmt = stmt.on_conflict_do_update(
        index_elements=list(columns),
        index_where=predicate,
        set_=_upsert_set(stmt, values),
    ).returning(
        RECORD.c.previous_digest,
        literal_column("(xmax = 0)").label("created"),
    )
    row = session.execute(stmt).one()
    created = bool(row.created)
    moved = old is not None and any(
        old[name] != values[name] for name in _LOCATION
    )
    return UpsertResult(
        created=created,
        digest_changed=old is not None and old["digest"] != record.digest,
        previous_digest=row.previous_digest,
        moved=moved,
    )


def create_candidate(session: Session, record: RecordWrite) -> UpsertResult:
    """
    Insert a candidate row only if its key is free.

    :param session: Unit-of-work session.
    :param record: Row content.
    :returns: The outcome.
    :raises CandidateExistsError: If the candidate exists.
    """
    columns, _predicate = _CONFLICT_KEYS[RecordState.CANDIDATE]
    stmt = (
        insert(RECORD)
        .values(convert.record_values(record, RecordState.CANDIDATE))
        .on_conflict_do_nothing(index_elements=list(columns))
        .returning(RECORD.c.adr_uuid)
    )
    if session.execute(stmt).scalar_one_or_none() is None:
        raise CandidateExistsError(
            f"candidate {record.id} on ref {record.ref!r} exists"
        )
    return UpsertResult(
        created=True, digest_changed=False, previous_digest=None
    )


def get_record(
    session: Session,
    adr: AdrId,
    kind: RecordState,
    ref: str | None,
    visibility: Visibility,
) -> StoredRecord | None:
    """
    Fetch one visible record row by its key.

    :param session: Unit-of-work session.
    :param adr: The ADR's identity.
    :param kind: Published or candidate.
    :param ref: The candidate's ref (ignored for the published row).
    :param visibility: What the caller may see.
    :returns: The row, or ``None`` (also when it is hidden).
    """
    stmt = select(RECORD).where(
        _key_condition(adr, kind, ref), rows_visible(RECORD, visibility)
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else convert.stored_record(row)


def list_records(
    session: Session, adr: AdrId, visibility: Visibility
) -> list[StoredRecord]:
    """
    List every visible row of an ADR.

    :param session: Unit-of-work session.
    :param adr: The ADR's identity.
    :param visibility: What the caller may see.
    :returns: The published row first, then candidates by ref.
    """
    stmt = (
        select(RECORD)
        .where(is_adr(adr), rows_visible(RECORD, visibility))
        .order_by(~PUBLISHED, RECORD.c.ref)
    )
    rows = session.execute(stmt).mappings()
    return [convert.stored_record(row) for row in rows]
