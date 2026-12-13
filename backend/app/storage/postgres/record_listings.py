"""
Read-only listing queries over the record table of the PostgreSQL store.

Queries that serve views rather than single-row access: the published
rows that can affect one record's relationships, and the facet counts
for the filter UI.

Public API: :func:`list_relationship_candidates`, :func:`list_facets`.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.domain.relationships import RecordSummary
from app.domain.values import Links, RecordKind
from app.storage.port import FacetEntry
from app.storage.postgres.records import PUBLISHED, RECORD


def list_relationship_candidates(
    session: Session,
    self_uuid: uuid.UUID,
    link_targets: Collection[uuid.UUID],
) -> list[RecordSummary]:
    """
    List the published rows that can affect one record's relationships.

    Instead of every published row, this returns only the rows that
    :class:`~app.domain.relationships.RelationshipIndex` could use for
    *self_uuid*'s view:

    - rows whose UUID is one of *link_targets* (the record's own
      outbound links);
    - rows that link to *self_uuid* via ``updates``, ``obsoletes`` or
      ``corrects`` (inbound links and errata).

    The record's own published row is not returned: the caller adds the
    row being viewed (see :mod:`app.services.record_relationships`).
    The planner still scans every published row (``links`` has no
    index), but only matching rows are sent to the client (see
    ``docs/developer/performance.rst``).

    :param session: Unit-of-work session.
    :param self_uuid: The viewed record's own UUID.
    :param link_targets: UUIDs the viewed record's own ``updates``,
        ``obsoletes`` and ``corrects`` links target.
    :returns: One summary per matching published ADR, ordered by UUID.
    """
    target = str(self_uuid)
    stmt = (
        select(
            RECORD.c.adr_uuid,
            RECORD.c.links,
            RECORD.c.record_kind,
            RECORD.c.draft,
        )
        .where(
            PUBLISHED,
            RECORD.c.adr_uuid != self_uuid,
            or_(
                RECORD.c.adr_uuid.in_(list(link_targets)),
                RECORD.c.links["updates"].op("?")(target),
                RECORD.c.links["obsoletes"].op("?")(target),
                RECORD.c.links["corrects"].astext == target,
            ),
        )
        .order_by(RECORD.c.adr_uuid)
    )
    return [
        RecordSummary(
            adr_uuid=row["adr_uuid"],
            links=Links.from_dict(row["links"]),
            record_kind=RecordKind(row["record_kind"]),
            draft=row["draft"],
        )
        for row in session.execute(stmt).mappings()
    ]


def list_facets(session: Session) -> list[FacetEntry]:
    """
    Count decision UUIDs per ``(source_id, project)``, for filter UIs.

    Errata are not counted, matching the default search.

    :param session: Unit-of-work session.
    :returns: One entry per pair, ordered by source id then project.
    """
    stmt = (
        select(
            RECORD.c.source_id,
            RECORD.c.project,
            func.count(RECORD.c.adr_uuid.distinct()).label("count"),
        )
        .where(RECORD.c.record_kind == RecordKind.DECISION.value)
        .group_by(RECORD.c.source_id, RECORD.c.project)
        .order_by(RECORD.c.source_id, RECORD.c.project)
    )
    return [
        FacetEntry(
            source_id=row["source_id"],
            project=row["project"],
            count=row["count"],
        )
        for row in session.execute(stmt).mappings()
    ]
