"""
Read-only listing queries over the record table of the PostgreSQL store.

Queries that serve views rather than single-row access: the published
rows that can affect one record's relationships, and the facet counts
for the filter UI.

Links are stored fully qualified (``<namespace>:<uuid>``, see
:meth:`app.domain.values.Links.to_dict`), so an inbound link is found by
the viewed record's qualified identity and never matches the same UUID
in another namespace. Both queries return only rows the caller may see
(:func:`~app.storage.postgres.visibility_sql.rows_visible`), with one
exception: the published rows of hidden namespaces that update or
obsolete the viewed record. They change its display status (ADR 0027),
so they are returned **redacted in SQL**: only their namespace, which
of the two links they hold and their draft flag leave the database.
Their UUID, links, title, path and everything else stay behind, and
they come back as :class:`~app.domain.relationships.HiddenLink`, apart
from the summaries, so nothing can mistake them for a link target. The
store does not know the configuration, so this includes linkers of
namespaces that are no longer configured; the relationship index drops
those (:meth:`~app.domain.relationships.LinkScope.admits`).

Public API: :func:`list_relationship_candidates`, :func:`list_facets`.
"""

from collections.abc import Collection

from sqlalchemy import (
    ColumnElement,
    RowMapping,
    Select,
    and_,
    case,
    func,
    null,
    or_,
    select,
    tuple_,
)
from sqlalchemy.orm import Session

from app.domain.identity import AdrId
from app.domain.relationships import HiddenLink, RecordSummary
from app.domain.values import Links, LinkType, RecordKind
from app.domain.visibility import Visibility
from app.storage.port import FacetEntry
from app.storage.postgres.records import PUBLISHED, RECORD, is_adr
from app.storage.postgres.visibility_sql import rows_visible

#: Columns a redacted row returns as ``NULL``.
_SHOWN_COLUMNS = ("adr_uuid", "links", "record_kind")


def _summary(row: RowMapping) -> RecordSummary:
    """
    Build the relationship summary of one visible row.

    :param row: A visible row of :func:`list_relationship_candidates`.
    :returns: The summary.
    """
    return RecordSummary(
        adr_id=AdrId(row["namespace"], row["adr_uuid"]),
        links=Links.from_dict(row["links"]),
        record_kind=RecordKind(row["record_kind"]),
        draft=row["draft"],
    )


def _hidden_links(row: RowMapping, self_id: AdrId) -> list[HiddenLink]:
    """
    Build the links of one hidden linker to the viewed record.

    :param row: A redacted row of :func:`list_relationship_candidates`.
    :param self_id: The viewed record's identity.
    :returns: Its ``updated_by`` and ``obsoleted_by`` links, with its
        namespace and draft flag only.
    """
    held = (
        (LinkType.UPDATES, row["updates_self"]),
        (LinkType.OBSOLETES, row["obsoletes_self"]),
    )
    return [
        HiddenLink.of(link_type, row["namespace"], self_id, row["draft"])
        for link_type, holds in held
        if holds
    ]


def _shown(visible: ColumnElement[bool], column: str) -> ColumnElement[object]:
    """
    Select a column of visible rows only.

    :param visible: The visibility condition.
    :param column: Column name.
    :returns: The column, or SQL ``NULL`` for a hidden row.
    """
    return case((visible, RECORD.c[column]), else_=null()).label(column)


def _relationship_rows(
    self_id: AdrId, link_targets: Collection[AdrId], visibility: Visibility
) -> Select[tuple[object, ...]]:
    """
    Build the query of :func:`list_relationship_candidates`.

    :param self_id: The viewed record's own identity.
    :param link_targets: Targets of the viewed record's own links.
    :param visibility: What the caller may see.
    :returns: The statement: visible related rows, then hidden linkers
        with every column but the namespace, link flags and draft
        replaced by ``NULL``.
    """
    target = str(self_id)
    targets = [(adr.namespace, adr.uuid) for adr in link_targets]
    key = tuple_(RECORD.c.namespace, RECORD.c.adr_uuid)
    visible = rows_visible(RECORD, visibility)
    updates = RECORD.c.links["updates"].op("?")(target)
    obsoletes = RECORD.c.links["obsoletes"].op("?")(target)
    related = or_(
        key.in_(targets),
        updates,
        obsoletes,
        RECORD.c.links["corrects"].astext == target,
    )
    hidden_linker = and_(~visible, or_(updates, obsoletes))
    shown = visible.label("visible")
    return (
        select(
            RECORD.c.namespace,
            shown,
            *(_shown(visible, name) for name in _SHOWN_COLUMNS),
            updates.label("updates_self"),
            obsoletes.label("obsoletes_self"),
            RECORD.c.draft,
        )
        .where(
            PUBLISHED,
            ~is_adr(self_id),
            or_(and_(visible, related), hidden_linker),
        )
        .order_by(shown.desc(), RECORD.c.namespace, RECORD.c.adr_uuid)
    )


def list_relationship_candidates(
    session: Session,
    self_id: AdrId,
    link_targets: Collection[AdrId],
    visibility: Visibility,
) -> tuple[list[RecordSummary], list[HiddenLink]]:
    """
    List the published rows that can affect one record's relationships.

    Instead of every published row, this returns only the rows that
    :class:`~app.domain.relationships.RelationshipIndex` could use for
    *self_id*'s view:

    - rows whose identity is one of *link_targets* (the record's own
      outbound links);
    - rows that link to *self_id* via ``updates``, ``obsoletes`` or
      ``corrects`` (inbound links and errata).

    Both come from rows the caller may see. Rows of namespaces the
    caller cannot see that update or obsolete *self_id* are returned
    too, but only as their links to *self_id*
    (:class:`~app.domain.relationships.HiddenLink`; see the module
    docstring): the ``CASE`` columns replace everything but their
    namespace, link flags and draft flag with ``NULL``.

    The record's own published row is not returned: the caller adds the
    row being viewed (see :mod:`app.services.record_relationships`).
    The planner still scans every published row (``links`` has no
    index), but only matching rows are sent to the client (see
    ``docs/developer/performance.rst``).

    :param session: Unit-of-work session.
    :param self_id: The viewed record's own identity.
    :param link_targets: Targets of the viewed record's own
        ``updates``, ``obsoletes`` and ``corrects`` links.
    :param visibility: What the caller may see.
    :returns: One summary per matching visible published ADR, ordered
        by namespace and UUID, and the links of the hidden linkers to
        *self_id*, ordered only by what they show (namespace, link type,
        draft flag) so their order reveals nothing of their UUIDs.
    """
    stmt = _relationship_rows(self_id, link_targets, visibility)
    summaries: list[RecordSummary] = []
    hidden: list[HiddenLink] = []
    for row in session.execute(stmt).mappings():
        if row["visible"]:
            summaries.append(_summary(row))
        else:
            hidden.extend(_hidden_links(row, self_id))
    hidden.sort(key=lambda link: (link.namespace, link.link_type, link.dormant))
    return summaries, hidden


def list_facets(session: Session, visibility: Visibility) -> list[FacetEntry]:
    """
    Count decision ADRs per namespace, source and project, for filter UIs.

    A registration belongs to one namespace, so counting distinct UUIDs
    per group counts distinct ADRs. Errata are not counted, matching
    the default search, and neither are rows the caller cannot see.

    :param session: Unit-of-work session.
    :param visibility: What the caller may see.
    :returns: One entry per group, ordered by namespace, source id and
        project.
    """
    group = (RECORD.c.namespace, RECORD.c.source_id, RECORD.c.project)
    stmt = (
        select(
            *group,
            func.count(RECORD.c.adr_uuid.distinct()).label("count"),
        )
        .where(
            RECORD.c.record_kind == RecordKind.DECISION.value,
            rows_visible(RECORD, visibility),
        )
        .group_by(*group)
        .order_by(*group)
    )
    return [
        FacetEntry(
            namespace=row["namespace"],
            source_id=row["source_id"],
            project=row["project"],
            count=row["count"],
        )
        for row in session.execute(stmt).mappings()
    ]
