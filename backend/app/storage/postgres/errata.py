"""
Erratum queries of the PostgreSQL store.

The reverse lookup "errata of one decision" filters on the expression
``(links ->> 'corrects')`` with the decision's qualified identity
(``<namespace>:<uuid>``, as :meth:`app.domain.values.Links.to_dict`
stores it) and on the decision's namespace: errata stay in their
namespace. The expression is written with a literal key so it matches
the partial expression index ``ix_record_links_corrects`` (migration
``0001_initial``) exactly. A bound key (SQLAlchemy's
``links["corrects"].astext``) would not match the index in a generic
plan.

:func:`published_titles` returns the titles of published rows only: a
link resolves against published rows (see
:mod:`app.services.record_relationships`). It deliberately does not
filter on ``record_kind``, so an erratum of an erratum is labelled with
the corrected erratum's title, as its detail page does.

Both queries return only rows the caller may see
(:func:`~app.storage.postgres.visibility_sql.rows_visible`).

Public API: :data:`CORRECTS_TARGET`, :func:`list_errata_for`,
:func:`published_titles`.
"""

from collections.abc import Collection

from sqlalchemy import (
    ColumnElement,
    Table,
    Text,
    literal,
    literal_column,
    select,
    text,
    tuple_,
)
from sqlalchemy.orm import Session

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.storage.port import ErratumRow, RecordState
from app.storage.postgres import convert
from app.storage.postgres.models import RecordRow
from app.storage.postgres.visibility_sql import rows_visible

RECORD: Table = RecordRow.__table__  # type: ignore[assignment]

#: ``(links ->> 'corrects')``: the corrected decision as
#: ``<namespace>:<uuid>``, identical to the expression of
#: ``ix_record_links_corrects``.
CORRECTS_TARGET: ColumnElement[str] = RECORD.c.links.op(
    "->>", return_type=Text
)(literal_column("'corrects'"))

_ERRATUM_COLUMNS = (
    RECORD.c.kind,
    RECORD.c.source_id,
    RECORD.c.namespace,
    RECORD.c.project,
    RECORD.c.path,
    RECORD.c.ref,
    RECORD.c.adr_uuid,
    RECORD.c.digest,
    RECORD.c.title,
    RECORD.c.erratum,
    RECORD.c.updated_at,
    RECORD.c.issues,
    RECORD.c.draft,
)


def list_errata_for(
    session: Session, target: AdrId, visibility: Visibility
) -> list[ErratumRow]:
    """
    List published and candidate errata that correct one decision.

    :param session: Unit-of-work session.
    :param target: Identity of the corrected decision.
    :param visibility: What the caller may see.
    :returns: Visible errata of the target's namespace, published rows
        first, then by source, project, path, ref and UUID.
    """
    stmt = (
        select(*_ERRATUM_COLUMNS)
        .where(
            CORRECTS_TARGET == literal(str(target), Text),
            RECORD.c.namespace == target.namespace,
            text("record_kind = 'erratum'"),
            rows_visible(RECORD, visibility),
        )
        .order_by(
            RECORD.c.kind != RecordState.PUBLISHED.value,
            RECORD.c.source_id,
            RECORD.c.project,
            RECORD.c.path,
            RECORD.c.ref,
            RECORD.c.adr_uuid,
        )
    )
    rows = session.execute(stmt).mappings()
    return [convert.erratum_row(row) for row in rows]


def published_titles(
    session: Session, ids: Collection[AdrId], visibility: Visibility
) -> dict[AdrId, str]:
    """
    Look up the titles of the published rows of some ADRs.

    :param session: Unit-of-work session.
    :param ids: ADR identities; empty means no query.
    :param visibility: What the caller may see; nothing visible means
        no query.
    :returns: Title by identity, for ADRs with a visible published row.
    """
    if not ids or not visibility.namespaces:
        return {}
    key = tuple_(RECORD.c.namespace, RECORD.c.adr_uuid)
    stmt = select(RECORD.c.namespace, RECORD.c.adr_uuid, RECORD.c.title).where(
        RECORD.c.kind == RecordState.PUBLISHED.value,
        key.in_([(adr.namespace, adr.uuid) for adr in ids]),
        rows_visible(RECORD, visibility),
    )
    return {
        AdrId(row.namespace, row.adr_uuid): row.title
        for row in session.execute(stmt)
    }
