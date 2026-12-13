"""
Read-only listing queries over the record table of the PostgreSQL store.

Queries that serve views rather than single-row access: the published
rows that can affect one record's relationships, and the facet counts
for the filter UI.

Links are stored fully qualified (``<namespace>:<uuid>``, see
:meth:`app.domain.values.Links.to_dict`), so an inbound link is found by
the viewed record's qualified identity and never matches the same UUID
in another namespace. Both queries return only rows the caller may see
(:func:`~app.storage.postgres.visibility_sql.rows_visible`).

Public API: :func:`list_relationship_candidates`, :func:`list_facets`.
"""

from collections.abc import Collection

from sqlalchemy import RowMapping, func, or_, select, tuple_
from sqlalchemy.orm import Session

from app.domain.identity import AdrId
from app.domain.relationships import RecordSummary
from app.domain.values import Links, RecordKind
from app.domain.visibility import Visibility
from app.storage.port import FacetEntry
from app.storage.postgres.records import PUBLISHED, RECORD, is_adr
from app.storage.postgres.visibility_sql import rows_visible

_SUMMARY_COLUMNS = ("namespace", "adr_uuid", "links", "record_kind", "draft")


def _summary(row: RowMapping) -> RecordSummary:
    """
    Build the relationship summary of one published row.

    :param row: Row with the :data:`_SUMMARY_COLUMNS`.
    :returns: The summary; bare link targets resolve to its namespace.
    """
    return RecordSummary(
        adr_id=AdrId(row["namespace"], row["adr_uuid"]),
        links=Links.from_dict(row["links"]),
        record_kind=RecordKind(row["record_kind"]),
        draft=row["draft"],
    )


def list_relationship_candidates(
    session: Session,
    self_id: AdrId,
    link_targets: Collection[AdrId],
    visibility: Visibility,
) -> list[RecordSummary]:
    """
    List the published rows that can affect one record's relationships.

    Instead of every published row, this returns only the rows that
    :class:`~app.domain.relationships.RelationshipIndex` could use for
    *self_id*'s view:

    - rows whose identity is one of *link_targets* (the record's own
      outbound links);
    - rows that link to *self_id* via ``updates``, ``obsoletes`` or
      ``corrects`` (inbound links and errata).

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
        by namespace and UUID.
    """
    target = str(self_id)
    targets = [(adr.namespace, adr.uuid) for adr in link_targets]
    key = tuple_(RECORD.c.namespace, RECORD.c.adr_uuid)
    stmt = (
        select(*(RECORD.c[name] for name in _SUMMARY_COLUMNS))
        .where(
            PUBLISHED,
            ~is_adr(self_id),
            rows_visible(RECORD, visibility),
            or_(
                key.in_(targets),
                RECORD.c.links["updates"].op("?")(target),
                RECORD.c.links["obsoletes"].op("?")(target),
                RECORD.c.links["corrects"].astext == target,
            ),
        )
        .order_by(RECORD.c.namespace, RECORD.c.adr_uuid)
    )
    return [_summary(row) for row in session.execute(stmt).mappings()]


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
