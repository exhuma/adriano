"""
Read-only record detail assembly.

:func:`get_record_detail` takes a :class:`~app.storage.port.
CatalogStore` (already inside a unit of work opened by the caller) plus
plain values, and returns a plain :class:`RecordDetail`; nothing here
imports FastAPI or a source adapter. Routers convert it with
``RecordDetailOut.model_validate(value)``.

The relationship part comes from
:mod:`app.services.record_relationships`, the errata part from
:mod:`app.services.errata_view`, the approval part from
:mod:`app.services.approval_view`; this module adds metadata,
provenance, freshness, the other rows of the ADR (siblings) and
legacy sign-offs. The row is found with
:func:`app.services.record_lookup.require_record`. Every approval state on
the page (the record, its siblings, its errata) is evaluated under the
policy of the record's namespace: the other rows of an ADR and its
errata share its namespace. Every read uses the caller's visibility,
so the page never shows a row, decision or registration the caller may
not see.

Public API: :class:`DetailContext`, :class:`RecordMetadata`,
:class:`RecordProvenance`, :class:`RecordFreshness`,
:class:`SiblingInfo`, :class:`RecordDetail`, :func:`get_record_detail`.
"""

import datetime
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.catalog_config import PolicyConfig, SourceRegistration
from app.domain import fields as domain_fields
from app.domain.approval import (
    ApprovalStateCode,
    DecisionEventView,
    Policy,
    evaluate,
)
from app.domain.issues import Issue
from app.domain.relationships import DisplayStatus
from app.domain.values import RecordKind, TitleSource
from app.domain.visibility import Visibility
from app.services.approval_summary import ApprovalSummary
from app.services.approval_view import (
    ApprovalViewer,
    build_approval,
    is_approvable,
)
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
from app.services.sources_view import is_stale
from app.storage.port import (
    CatalogStore,
    DecisionEvent,
    IntakeKind,
    JsonObject,
    PollStatus,
    RecordState,
    Registration,
    StoredRecord,
)

__all__ = [
    "DetailContext",
    "RecordDetail",
    "RecordFreshness",
    "RecordMetadata",
    "RecordProvenance",
    "SiblingInfo",
    "get_record_detail",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class DetailContext:
    """
    What a detail page is evaluated against, besides the visibility.

    :param policy: The approval policy of the addressed namespace (the
        record's), or why it has none.
    :param now: The current time (injected for testability).
    :param stale_after_minutes: Configured staleness threshold.
    :param reviewer: The caller, for ``approval.can_decide``; ``None``
        means nobody can decide.
    :param config_sources: The current configuration's registrations,
        for ``freshness.intake`` (empty for a registration removed from
        ``catalog.yaml``).
    :param namespaces: Ids of the configured namespaces; a link into
        any other is reported as ``unknown_namespace`` to a reader of
        all of them.
    """

    policy: PolicyConfig
    now: datetime.datetime
    stale_after_minutes: int
    namespaces: frozenset[str]
    reviewer: Reviewer | None = None
    config_sources: Sequence[SourceRegistration] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordMetadata:
    """
    Identity and authored metadata of one record.

    :param namespace: Namespace of the ADR.
    :param adr_uuid: Authored UUID: with the namespace, the ADR's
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

    namespace: str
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

    :param source_id: Registration id.
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref the content came from.
    :param source_url: Link to the content at the source, if any.
    :param updated_at: When this row's content digest last changed
        (for a candidate, effectively when it was last submitted).
    """

    source_id: str
    project: str
    path: str
    ref: str
    source_url: str | None
    updated_at: datetime.datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordFreshness:
    """
    Freshness of a record's owning registration.

    :param last_attempt_at: Start of the registration's latest poll
        attempt.
    :param last_success_at: Start of its latest fully successful poll.
    :param last_status: Outcome of its latest poll.
    :param stale: Whether the indexed content may not reflect the
        current published source (see :func:`is_stale`).
    :param intake: The owning registration's configured intake
        mechanisms (``poll``, ``push``, or both); empty when the
        registration is unknown. A registration without ``poll``
        intake is never polled, so staleness-by-polling does not
        apply to it.
    """

    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: PollStatus
    stale: bool
    intake: tuple[IntakeKind, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SiblingInfo:
    """
    One published or candidate row of the same ADR.

    Rows of one ADR share its namespace and UUID.

    :param namespace: The ADR's namespace.
    :param adr_uuid: The ADR's UUID (with :attr:`namespace`,
        :attr:`kind` and :attr:`ref`, the row key).
    :param kind: Published or candidate.
    :param source_id: Registration id.
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref of the content.
    :param digest: Content digest.
    :param title: Display title.
    :param decision_date: Displayed decision date.
    :param decision_date_inferred: Whether the date is only inferred.
    :param approval_state: Approval state of this sibling's digest.
    :param approvable: Whether this sibling's content can be decided.
    """

    namespace: str
    adr_uuid: uuid.UUID
    kind: RecordState
    source_id: str
    project: str
    path: str
    ref: str
    digest: str
    title: str
    decision_date: datetime.date | None
    decision_date_inferred: bool
    approval_state: ApprovalStateCode
    approvable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordDetail:
    """
    Everything the record detail page shows.

    :param metadata: Identity and authored metadata.
    :param issues: Stored validation issues followed by read-time
        relationship issues (``missing_target``, ``unknown_namespace``,
        ``erratum_target_is_erratum``).
    :param rendered_html: Sanitized HTML rendering of the body.
    :param provenance: Where the content came from.
    :param freshness: Freshness of the owning registration.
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
    """

    metadata: RecordMetadata
    issues: tuple[Issue, ...]
    rendered_html: str
    provenance: RecordProvenance
    freshness: RecordFreshness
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


def _metadata(record: StoredRecord) -> RecordMetadata:
    """Build :class:`RecordMetadata` from a stored row."""
    return RecordMetadata(
        namespace=record.namespace,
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


def _provenance(record: StoredRecord) -> RecordProvenance:
    """Build :class:`RecordProvenance` from a stored row."""
    return RecordProvenance(
        source_id=record.source_id,
        project=record.project,
        path=record.path,
        ref=record.ref,
        source_url=record.source_url,
        updated_at=record.updated_at,
    )


def _freshness(
    registration: Registration | None,
    config_source: SourceRegistration | None,
    now: datetime.datetime,
    stale_after_minutes: int,
) -> RecordFreshness:
    """Build :class:`RecordFreshness` for one record's registration."""
    return RecordFreshness(
        last_attempt_at=registration.last_attempt_at if registration else None,
        last_success_at=registration.last_success_at if registration else None,
        last_status=(
            registration.last_status if registration else PollStatus.NEVER
        ),
        stale=is_stale(registration, now, stale_after_minutes),
        intake=(
            tuple(sorted(config_source.intake, key=lambda k: k.value))
            if config_source
            else ()
        ),
    )


def _siblings(
    record: StoredRecord,
    rows: Iterable[StoredRecord],
    policy: Policy | None,
    events: Iterable[DecisionEvent],
) -> tuple[SiblingInfo, ...]:
    """
    Build :class:`SiblingInfo` rows, each with its own approval state.

    :param record: The viewed row, which is not its own sibling.
    :param rows: Every row of the record's ADR.
    :param policy: The policy of the record's namespace, or ``None``.
    :param events: The ADR's decisions.
    :returns: The other rows.
    """
    views = [event.as_view() for event in events]
    return tuple(
        _sibling(row, policy, views) for row in rows if not row.is_row(record)
    )


def _sibling(
    sibling: StoredRecord,
    policy: Policy | None,
    events: Sequence[DecisionEventView],
) -> SiblingInfo:
    """Build one :class:`SiblingInfo` with its approval state."""
    approvable = is_approvable(sibling)
    return SiblingInfo(
        namespace=sibling.namespace,
        adr_uuid=sibling.adr_uuid,
        kind=sibling.kind,
        source_id=sibling.source_id,
        project=sibling.project,
        path=sibling.path,
        ref=sibling.ref,
        digest=sibling.digest,
        title=sibling.title,
        decision_date=sibling.decision_date,
        decision_date_inferred=sibling.decision_date_inferred,
        approval_state=evaluate(
            policy, events, sibling.digest, approvable, draft=sibling.draft
        ).state,
        approvable=approvable,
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


def _record_freshness(
    store: CatalogStore,
    record: StoredRecord,
    context: DetailContext,
    visibility: Visibility,
) -> RecordFreshness:
    """
    Describe the freshness of the record's registration.

    :param store: Store of the caller's unit of work.
    :param record: The viewed row.
    :param context: The current time, threshold and configuration.
    :param visibility: What the caller may see.
    :returns: The freshness.
    """
    registration = store.get_registration(
        record.source_id, visibility=visibility
    )
    config_source = next(
        (s for s in context.config_sources if s.id == record.source_id), None
    )
    return _freshness(
        registration, config_source, context.now, context.stale_after_minutes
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
    :param context: Policy, time, threshold, reviewer, configured
        registrations and namespaces the page is evaluated against.
    :param visibility: What the caller may see.
    :returns: The detail.
    :raises app.errors.NotFoundError: ``record_not_found`` for an
        unknown or hidden record, or an unknown namespace (see
        :func:`~app.services.record_lookup.require_record`).
    """
    record = require_record(store, address, visibility=visibility)
    siblings = store.list_records(record.id, visibility=visibility)
    events = store.list_decisions(record.id, visibility=visibility)
    relationships = build_relationships(
        store, record, visibility=visibility, namespaces=context.namespaces
    )
    policy = context.policy.policy
    errata = build_errata(
        store, relationships.errata, policy, visibility=visibility
    )
    return RecordDetail(
        metadata=_metadata(record),
        issues=tuple(record.issues) + relationships.issues,
        rendered_html=record.rendered_html,
        provenance=_provenance(record),
        freshness=_record_freshness(store, record, context, visibility),
        outbound_links=relationships.outbound_links,
        inbound_links=relationships.inbound_links,
        errata=errata.errata,
        errata_summary=errata.summary,
        erratum=erratum_content(record.erratum),
        erratum_for=relationships.erratum_for,
        status=relationships.status,
        siblings=_siblings(record, siblings, policy, events),
        legacy_signoff_unverified=_legacy_signoff(record.metadata),
        approval=build_approval(
            record=record,
            siblings=siblings,
            events=events,
            policy=context.policy,
            viewer=ApprovalViewer(
                reviewer=context.reviewer,
                full=record.namespace in visibility.full,
            ),
        ),
    )
