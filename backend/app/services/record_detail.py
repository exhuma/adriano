"""
Read-only record detail assembly.

:func:`get_record_detail` takes a :class:`~app.storage.port.
CatalogStore` (already inside a unit of work opened by the caller) plus
plain values, and returns a plain :class:`RecordDetail`; nothing here
imports FastAPI. Routers convert it with
``RecordDetailOut.model_validate(value)``.

The relationship part comes from
:mod:`app.services.record_relationships`, the errata part from
:mod:`app.services.errata_view`, the approval part from
:mod:`app.services.approval_view`, the other rows of the ADR
(siblings) from :mod:`app.services.record_siblings`; this module adds
metadata, provenance, freshness and legacy sign-offs. The row is found with
:func:`app.services.record_lookup.require_record`. Every approval state on
the page (the record, its siblings, its errata) is evaluated under the
policy of the record's space: the other rows of an ADR and its
errata share its space. Every read uses the caller's visibility,
so the page never shows a row, decision or source the caller may
not see.

At the published level of a public space (ADR 0028) the reads
return published rows only, so the siblings and errata are published
rows, there are no competing candidates and divergence names no
candidate row; the decisions come redacted, the freshness and the
provenance's ``source_url`` are ``None`` (source state and location
are internal) and no diff is available. Whether the caller reads the
record's space fully is asked once
(:meth:`~app.domain.visibility.Visibility.reads_fully`) and drives all
four.
"""

import datetime
import uuid
from dataclasses import dataclass

from app.domain import fields as domain_fields
from app.domain.approval import Policy
from app.domain.issues import Issue
from app.domain.relationships import DisplayStatus
from app.domain.values import RecordKind, TitleSource
from app.domain.visibility import Visibility
from app.services.approval_summary import ApprovalSummary
from app.services.approval_view import ApprovalViewer, build_approval
from app.services.decisions import Reviewer
from app.services.errata_view import (
    ErrataSummary,
    ErratumContentInfo,
    ErratumInfo,
    build_errata,
    erratum_content,
)
from app.services.record_lookup import RecordAddress, require_record
from app.services.record_relationships import (
    ErratumForInfo,
    InboundLinkInfo,
    OutboundLinkInfo,
    build_relationships,
)
from app.services.record_siblings import SiblingInfo, build_siblings
from app.services.sources_view import is_stale
from app.storage.port import (
    CatalogStore,
    JsonObject,
    RecordState,
    StoredRecord,
    SyncStatus,
)

__all__ = [
    "DetailContext",
    "RecordDetail",
    "RecordFreshness",
    "RecordMetadata",
    "RecordProvenance",
    "get_record_detail",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class DetailContext:
    """
    What a detail page is evaluated against, besides the visibility.

    :param policy: The approval policy of the addressed space (the
        record's).
    :param now: The current time.
    :param spaces: Short names of the existing spaces; a link into any
        other is reported as ``unknown_space`` to a reader of all of
        them.
    :param reviewer: The caller, for ``approval.can_decide``; ``None``
        means nobody can decide.
    """

    policy: Policy
    now: datetime.datetime
    spaces: frozenset[str]
    reviewer: Reviewer | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordMetadata:
    """
    Identity and authored metadata of one record.

    :param space: Space of the ADR.
    :param adr_uuid: Authored UUID: with the space, the ADR's
        identity.
    :param decision_date: Displayed decision date.
    :param decision_date_inferred: Whether the date is only inferred
        from the filename.
    :param kind: Published or candidate.
    :param record_kind: Decision or erratum.
    :param draft: Whether the content is a draft.
    :param title: Display title.
    :param title_source: Where the title came from.
    :param digest: Canonical digest of the current content.
    :param previous_digest: Digest before the latest content change.
    """

    space: str
    adr_uuid: uuid.UUID
    decision_date: datetime.date | None
    decision_date_inferred: bool
    kind: RecordState
    record_kind: RecordKind
    draft: bool
    title: str
    title_source: TitleSource
    digest: str
    previous_digest: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordProvenance:
    """
    Where a record's content came from.

    :param source_id: Id of the source.
    :param source: Name of the source.
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref the content came from.
    :param source_url: Link to the content at the source, if any;
        ``None`` when the caller sees the space only at the
        published level, since it can name a server path or an internal
        host.
    :param updated_at: When this row's content digest last changed
        (for a candidate, effectively when it was last submitted).
    """

    source_id: uuid.UUID
    source: str
    project: str
    path: str
    ref: str
    source_url: str | None
    updated_at: datetime.datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordFreshness:
    """
    Whether a record still shows what its source holds.

    :param last_attempt_at: End of the latest sync of the source.
    :param last_success_at: End of its latest sync that did not fail.
    :param last_status: How its latest sync ended.
    :param stale: Whether the indexed content may be out of date (see
        :func:`~app.services.sources_view.is_stale`).
    """

    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: SyncStatus
    stale: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordDetail:
    """
    Everything the record detail page shows.

    :param metadata: Identity and authored metadata.
    :param issues: Stored validation issues followed by read-time
        relationship issues (``missing_target``, ``unknown_space``,
        ``erratum_target_is_erratum``).
    :param rendered_html: Sanitized HTML rendering of the body.
    :param provenance: Where the content came from.
    :param freshness: Freshness of the source; ``None``
        when the caller sees the space only at the published level.
    :param outbound_links: Resolved outbound links, authored order;
        placeholders for targets the caller cannot read.
    :param inbound_links: Inbound ``updated_by``/``obsoleted_by`` links;
        placeholders for linkers the caller cannot read.
    :param errata: Errata correcting this record (published first,
        then candidates), each with its own approval state.
    :param errata_summary: Counts for the top notice.
    :param erratum: For an erratum, its structured content.
    :param erratum_for: For an erratum, the decision it corrects.
    :param status: Derived display status.
    :param siblings: The other rows (published and candidates) of
        this record's ADR.
    :param legacy_signoff_unverified: Unverified legacy
        ``signed-off-by`` values; never an approval.
    :param approval: Approval state, policy summary and history.
    :param diff_available: Whether the caller may compare revisions:
        only a caller who reads the space fully may (ADR 0028).
    """

    metadata: RecordMetadata
    issues: tuple[Issue, ...]
    rendered_html: str
    provenance: RecordProvenance
    freshness: RecordFreshness | None
    outbound_links: tuple[OutboundLinkInfo, ...]
    inbound_links: tuple[InboundLinkInfo, ...]
    errata: tuple[ErratumInfo, ...]
    errata_summary: ErrataSummary
    erratum: ErratumContentInfo | None
    erratum_for: ErratumForInfo | None
    status: DisplayStatus
    siblings: tuple[SiblingInfo, ...]
    legacy_signoff_unverified: tuple[str, ...]
    approval: ApprovalSummary
    diff_available: bool


def _metadata(record: StoredRecord) -> RecordMetadata:
    """Build :class:`RecordMetadata` from a stored row."""
    return RecordMetadata(
        space=record.space,
        adr_uuid=record.adr_uuid,
        decision_date=record.decision_date,
        decision_date_inferred=record.decision_date_inferred,
        kind=record.kind,
        record_kind=record.record_kind,
        draft=record.draft,
        title=record.title,
        title_source=record.title_source,
        digest=record.digest,
        previous_digest=record.previous_digest,
    )


def _provenance(record: StoredRecord, *, full: bool) -> RecordProvenance:
    """
    Build :class:`RecordProvenance` from a stored row.

    The source, project, path and ref are catalog labels; the
    source URL is source configuration, internal at the published level
    (ADR 0028).

    :param record: The viewed row.
    :param full: Whether the caller reads the row's space fully.
    :returns: The provenance.
    """
    return RecordProvenance(
        source_id=record.source_id,
        source=record.source,
        project=record.project,
        path=record.path,
        ref=record.ref,
        source_url=record.source_url if full else None,
        updated_at=record.updated_at,
    )


def _legacy_signoff(metadata: JsonObject) -> tuple[str, ...]:
    """
    Read the unverified legacy ``signed-off-by`` values, if any.

    Re-runs the same field validator used at ingest
    (:func:`app.domain.fields.parse_text_list`) over the stored raw
    frontmatter so the displayed values match what was validated,
    without duplicating that logic; the issues it could also return are
    not needed here (they are already in the record's stored issues).

    :param metadata: The record's stored frontmatter.
    :returns: The unverified sign-off entries.
    """
    raw = metadata.get("signed-off-by")
    if raw is None:
        return ()
    values, _issues = domain_fields.parse_text_list(raw, "signed-off-by")
    return values


def _freshness(
    store: CatalogStore,
    record: StoredRecord,
    now: datetime.datetime,
    visibility: Visibility,
) -> RecordFreshness | None:
    """
    Describe the freshness of the record's source.

    :param store: Store of the caller's unit of work.
    :param record: The viewed row.
    :param now: The current time.
    :param visibility: What the caller may see.
    :returns: The freshness; ``None`` at the published level, which
        shows nothing about sources (ADR 0028).
    """
    source = store.get_source(record.source_id, visibility=visibility)
    if source is None:
        return None
    return RecordFreshness(
        last_attempt_at=source.last_attempt_at,
        last_success_at=source.last_success_at,
        last_status=source.last_status,
        stale=is_stale(source, now),
    )


def get_record_detail(
    store: CatalogStore,
    address: RecordAddress,
    context: DetailContext,
    *,
    visibility: Visibility,
) -> RecordDetail:
    """
    Assemble everything the record detail page shows.

    Every part is read with the caller's visibility; a row the caller
    may not see is reported like an unknown one.

    :param store: Store of the caller's unit of work.
    :param address: The record row: ADR and optional candidate ref
        (see :func:`~app.services.record_lookup.find_record`).
    :param context: Policy, time, reviewer and spaces the page is
        evaluated against.
    :param visibility: What the caller may see.
    :returns: The detail.
    :raises app.errors.NotFoundError: ``record_not_found`` for an
        unknown or hidden record, or an unknown space (see
        :func:`~app.services.record_lookup.require_record`).
    """
    record = require_record(store, address, visibility=visibility)
    full = visibility.reads_fully(record.space)
    siblings = store.list_records(record.id, visibility=visibility)
    events = store.list_decisions(record.id, visibility=visibility)
    relationships = build_relationships(
        store, record, visibility=visibility, spaces=context.spaces
    )
    policy = context.policy
    errata = build_errata(
        store, relationships.errata, policy, visibility=visibility
    )
    return RecordDetail(
        metadata=_metadata(record),
        issues=tuple(record.issues) + relationships.issues,
        rendered_html=record.rendered_html,
        provenance=_provenance(record, full=full),
        freshness=_freshness(store, record, context.now, visibility),
        outbound_links=relationships.outbound_links,
        inbound_links=relationships.inbound_links,
        errata=errata.errata,
        errata_summary=errata.summary,
        erratum=erratum_content(record.erratum),
        erratum_for=relationships.erratum_for,
        status=relationships.status,
        siblings=build_siblings(record, siblings, policy, events),
        legacy_signoff_unverified=_legacy_signoff(record.metadata),
        approval=build_approval(
            record=record,
            siblings=siblings,
            events=events,
            policy=policy,
            viewer=ApprovalViewer(reviewer=context.reviewer, full=full),
        ),
        diff_available=full,
    )
