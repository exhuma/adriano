"""
Response models for search results and the record detail page.

Field names match the :mod:`app.services.search`,
:mod:`app.services.record_detail` and
:mod:`app.services.record_relationships` dataclasses they are built
from, so every model here reads straight off those dataclasses
through ``model_validate`` (``from_attributes=True``); none of this
module performs business logic.
"""

import datetime
import uuid

from pydantic import BaseModel, ConfigDict

from app.domain.approval import ApprovalStateCode, DecisionAction, PolicyStatus
from app.domain.errata import ErratumType
from app.domain.issues import IssueCode, Severity
from app.domain.relationships import DisplayStatus, InboundType
from app.domain.values import LinkType, RecordKind, TitleSource
from app.services.approval_summary import DivergenceKind
from app.storage.port import IntakeKind, PollStatus, RecordState


class IssueOut(BaseModel):
    """One validation finding."""

    model_config = ConfigDict(from_attributes=True)

    severity: Severity
    code: IssueCode
    message: str


class IssueCountsOut(BaseModel):
    """Stored-issue counts of one record, by severity."""

    model_config = ConfigDict(from_attributes=True)

    error: int
    warning: int


class SearchItemOut(BaseModel):
    """One search result row."""

    model_config = ConfigDict(from_attributes=True)

    namespace: str
    adr_uuid: uuid.UUID
    title: str
    source_id: str
    project: str
    path: str
    ref: str
    kind: RecordState
    record_kind: RecordKind
    approval_state: ApprovalStateCode
    approvable: bool
    issue_counts: IssueCountsOut
    erratum_for_title: str | None


class SearchPageOut(BaseModel):
    """One page of search results."""

    model_config = ConfigDict(from_attributes=True)

    items: list[SearchItemOut]
    total: int
    page: int
    page_size: int


class MetadataOut(BaseModel):
    """Identity and authored metadata of one record."""

    model_config = ConfigDict(from_attributes=True)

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


class ProvenanceOut(BaseModel):
    """
    Where a record's content came from.

    ``source_url`` is ``null`` at the published level: it can name a
    server path or an internal host, and source configuration is
    internal (ADR 0028).
    """

    model_config = ConfigDict(from_attributes=True)

    source_id: str
    project: str
    path: str
    ref: str
    source_url: str | None
    updated_at: datetime.datetime


class FreshnessOut(BaseModel):
    """Freshness of a record's owning registration."""

    model_config = ConfigDict(from_attributes=True)

    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: PollStatus
    stale: bool
    intake: list[IntakeKind]


class OutboundLinkOut(BaseModel):
    """
    One outbound link and how it resolved.

    ``restricted`` is true when the caller cannot read the target's
    namespace: the link is a placeholder with the target's namespace and
    the authored UUID only; ``target_title`` is null and ``resolved`` is
    false, whether or not the target exists.
    """

    model_config = ConfigDict(from_attributes=True)

    link_type: LinkType
    target_namespace: str
    target_uuid: uuid.UUID
    resolved: bool
    target_title: str | None
    restricted: bool


class InboundLinkOut(BaseModel):
    """
    A link from another record to the one being viewed.

    ``draft`` is true when the linking record is a draft: the link is
    listed but does not change ``status`` yet. ``restricted`` is true
    when the caller cannot read the linking record: the link still
    counts for ``status`` and only names its type and
    ``source_namespace``; ``source_uuid`` and ``source_title`` are null
    and ``draft`` is false (a dormant link the caller cannot read is not
    listed). ``source_namespace`` is null too when the caller sees the
    viewed record's namespace only at the published level: it names no
    namespace the caller cannot read.
    """

    model_config = ConfigDict(from_attributes=True)

    link_type: InboundType
    source_namespace: str | None
    source_uuid: uuid.UUID | None
    source_title: str | None
    draft: bool
    restricted: bool


class ErratumOut(BaseModel):
    """
    One erratum (published or candidate) of the record being viewed.

    ``approval_state`` is the erratum's own state: ``pending`` /
    ``policy_missing`` = reported, ``accepted`` = verified,
    ``rejected``, ``changed_since_acceptance``; ``not_required`` means
    no review is required; ``draft`` means it is still being written.
    ``has_content`` is false (and the content fields empty) for a row
    stored before erratum content was.
    """

    model_config = ConfigDict(from_attributes=True)

    namespace: str
    adr_uuid: uuid.UUID
    kind: RecordState
    ref: str
    source_id: str
    project: str
    path: str
    title: str
    type: ErratumType | None
    section: str | None
    reported_by: str | None
    reported_date: datetime.date | None
    original_html: str | None
    corrected_html: str
    notes_html: str | None
    approval_state: ApprovalStateCode
    approvable: bool
    digest: str
    updated_at: datetime.datetime
    has_content: bool


class ErrataSummaryOut(BaseModel):
    """
    Counts of the record's errata for the top notice.

    ``total``/``verified``/``reported``/``rejected``/``changed`` count
    published errata only (``not_required`` counts as verified);
    ``proposed`` counts candidate errata; ``draft`` counts draft errata,
    published or proposed, which are in none of the other counts.
    """

    model_config = ConfigDict(from_attributes=True)

    total: int
    verified: int
    reported: int
    rejected: int
    changed: int
    proposed: int
    draft: int


class ErratumContentOut(BaseModel):
    """The structured content of an erratum (on its own page)."""

    model_config = ConfigDict(from_attributes=True)

    type: ErratumType | None
    section: str | None
    reported_by: str | None
    reported_date: datetime.date | None
    original_html: str | None
    corrected_html: str
    notes_html: str | None


class ErratumForOut(BaseModel):
    """The decision an erratum corrects, resolved like outbound links."""

    model_config = ConfigDict(from_attributes=True)

    namespace: str
    uuid: uuid.UUID
    title: str | None
    resolved: bool


class SiblingOut(BaseModel):
    """One published or candidate row of the same ADR."""

    model_config = ConfigDict(from_attributes=True)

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


class PolicySummaryOut(BaseModel):
    """The approval policy of the record's namespace, or why it has none."""

    model_config = ConfigDict(from_attributes=True)

    status: PolicyStatus
    id: str | None
    version: int | None
    required: bool | None
    allow_self_approval: bool | None


class DecisionProvenanceOut(BaseModel):
    """The decided row as it was at decision time."""

    model_config = ConfigDict(from_attributes=True)

    kind: str | None
    source_id: str | None
    project: str | None
    ref: str | None
    path: str | None
    source_url: str | None


class DecisionSummaryOut(BaseModel):
    """
    One append-only decision event of the record's ADR.

    ``actor_*``, ``comment`` and ``provenance`` are ``null`` when the
    caller sees the namespace only at the published level
    (``ApprovalOut.redacted``).
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    digest: str
    current_digest: bool
    action: DecisionAction
    actor_issuer: str | None
    actor_subject: str | None
    actor_display: str | None
    comment: str | None
    policy_id: str
    policy_version: int
    provenance: DecisionProvenanceOut | None
    created_at: datetime.datetime


class RecordRefOut(BaseModel):
    """One row of an ADR: its identity and the ref it was read from."""

    model_config = ConfigDict(from_attributes=True)

    namespace: str
    adr_uuid: uuid.UUID
    ref: str


class DivergenceOut(BaseModel):
    """Content divergence between the rows of the record's ADR."""

    model_config = ConfigDict(from_attributes=True)

    kind: DivergenceKind
    other_digest: str
    other_rows: list[RecordRefOut]
    other_accepted: bool
    message: str


class CompetingCandidateOut(BaseModel):
    """Another candidate of the ADR with different content."""

    model_config = ConfigDict(from_attributes=True)

    namespace: str
    adr_uuid: uuid.UUID
    ref: str
    path: str
    digest: str
    approval_state: ApprovalStateCode
    approvable: bool


class ApprovalOut(BaseModel):
    """
    Approval state of a record's current content, for the caller.

    ``redacted`` is true when the caller sees the record's namespace
    only at the published level: the history names no reviewer and
    holds no comment or provenance, and ``can_decide`` is false.
    """

    model_config = ConfigDict(from_attributes=True)

    state: ApprovalStateCode
    needs_approval: bool
    digest: str
    policy: PolicySummaryOut
    history: list[DecisionSummaryOut]
    approvable: bool
    approval_blocker: str | None
    last_accepted_digest: str | None
    can_decide: bool
    decide_blocked_code: str | None
    decide_blocked_reason: str | None
    divergence: DivergenceOut | None
    competing_candidates: list[CompetingCandidateOut]
    redacted: bool


class RecordDetailOut(BaseModel):
    """
    Everything the record detail page shows.

    At the published level (the caller sees the namespace only there)
    ``freshness`` and ``provenance.source_url`` are ``null``, since
    source state and location are internal, and ``diff_available`` is
    false, since the diff route refuses them.
    """

    model_config = ConfigDict(from_attributes=True)

    metadata: MetadataOut
    issues: list[IssueOut]
    rendered_html: str
    provenance: ProvenanceOut
    freshness: FreshnessOut | None
    outbound_links: list[OutboundLinkOut]
    inbound_links: list[InboundLinkOut]
    errata: list[ErratumOut]
    errata_summary: ErrataSummaryOut
    erratum: ErratumContentOut | None
    erratum_for: ErratumForOut | None
    status: DisplayStatus
    siblings: list[SiblingOut]
    legacy_signoff_unverified: list[str]
    approval: ApprovalOut
    diff_available: bool


class DiffEndpointOut(BaseModel):
    """One side of a diff."""

    model_config = ConfigDict(from_attributes=True)

    digest: str
    label: str
    decided_at: datetime.datetime | None


class RecordDiffOut(BaseModel):
    """A unified diff between two stored snapshots of one ADR."""

    model_config = ConfigDict(from_attributes=True)

    namespace: str
    adr_uuid: uuid.UUID
    base: DiffEndpointOut | None
    target: DiffEndpointOut
    reason: str | None
    unified_diff: str
    identical: bool
    lines_added: int
    lines_removed: int
