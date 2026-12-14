"""
Errata part of the record detail page (read-only).

Converts the erratum rows that belong to a record (resolved by
:mod:`app.services.record_relationships`) into :class:`ErratumInfo`
values, each with the approval state of the erratum's **own** ADR
(namespace and UUID) and digest, and counts them in :class:`ErrataSummary` for
the page's top notice. The corrected record's own digest, approval
state and history are never involved: an erratum is a separate record
with its own accept/reject workflow.

Approval state per erratum uses :func:`app.domain.approval.evaluate`
with the same ``approvable`` rule as the record detail
(:func:`app.services.approval_view.is_approvable`). The decision events
of all errata are read with **one** query
(:meth:`~app.storage.port.CatalogStore.list_decisions_for`), so the
detail endpoint's query count does not grow with the number of errata.
At the published level of a public namespace they come redacted
(ADR 0028); the states need only their digests, actions and times.

Summary counts (drafts are counted in ``draft``, whether published or
proposed; of the others, candidates are proposals and are counted in
``proposed``, published errata by state):

- ``accepted`` -> ``verified``;
- ``not_required`` -> ``verified`` as well: the policy requires no
  review, so a published erratum stands as published (the raw
  ``approval_state`` stays on each item so the UI can label it
  precisely);
- ``rejected`` -> ``rejected``;
- ``changed_since_acceptance`` -> ``changed`` (verified content was
  edited; not counted as verified);
- ``pending`` and ``policy_missing`` -> ``reported``.

``total`` is ``verified + reported + rejected + changed``: drafts and
proposals are not part of it.

An erratum's own page gets no rows (errata correct decisions, see
:mod:`app.services.record_relationships`), so its summary is all
zeros.

Public API: :class:`ErratumContentInfo`, :class:`ErratumInfo`,
:class:`ErrataSummary`, :class:`ErrataView`, :func:`erratum_content`,
:func:`build_errata`.
"""

import datetime
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.domain.approval import (
    ApprovalStateCode,
    DecisionEventView,
    Policy,
    evaluate,
)
from app.domain.errata import ErratumType
from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.services.approval_view import is_approvable
from app.storage.port import (
    CatalogStore,
    ErratumRow,
    RecordState,
    StoredErratum,
)

__all__ = [
    "ErrataSummary",
    "ErrataView",
    "ErratumContentInfo",
    "ErratumInfo",
    "build_errata",
    "erratum_content",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class ErratumContentInfo:
    """
    The structured content of one erratum.

    :param type: ``technical`` or ``editorial``, ``None`` if invalid.
    :param section: Where in the decision the error is, if given.
    :param reported_by: Free-text reporter (informational only).
    :param reported_date: Authored report date, if valid.
    :param original_html: Sanitized "Original text" HTML, if any.
    :param corrected_html: Sanitized "Corrected text" HTML.
    :param notes_html: Sanitized notes HTML, if any.
    """

    type: ErratumType | None
    section: str | None
    reported_by: str | None
    reported_date: datetime.date | None
    original_html: str | None
    corrected_html: str
    notes_html: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ErratumInfo:
    """
    One erratum (published or candidate) of the viewed record.

    Content fields are ``None`` (and ``corrected_html`` empty) when the
    row was stored before erratum content was (``has_content`` false).

    :param namespace: The erratum's namespace (the viewed record's).
    :param adr_uuid: The erratum's UUID (with :attr:`namespace`,
        :attr:`ref` and :attr:`kind`, its row key).
    :param kind: ``published`` or ``candidate`` (a proposal).
    :param ref: Branch/ref of the erratum content.
    :param source_id: Registration id of the erratum.
    :param project: Project path of the erratum.
    :param path: File path of the erratum.
    :param title: Erratum display title.
    :param type: Erratum type.
    :param section: Section of the decision, if given.
    :param reported_by: Free-text reporter.
    :param reported_date: Report date.
    :param original_html: "Original text" HTML.
    :param corrected_html: "Corrected text" HTML.
    :param notes_html: Notes HTML.
    :param approval_state: Approval state of the erratum's own digest.
    :param approvable: Whether the erratum's content can be decided.
    :param digest: The erratum's current digest.
    :param updated_at: When the erratum's content last changed.
    :param has_content: Whether structured content is stored.
    """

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


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrataSummary:
    """
    Errata counts for the top notice; see the module docstring.

    :param total: Published errata.
    :param verified: Published errata accepted (or not requiring
        review).
    :param reported: Published errata awaiting review.
    :param rejected: Published errata rejected.
    :param changed: Published errata changed since acceptance.
    :param proposed: Candidate (proposed) errata that are not drafts.
    :param draft: Draft errata, published or proposed.
    """

    total: int
    verified: int
    reported: int
    rejected: int
    changed: int
    proposed: int
    draft: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ErrataView:
    """
    The errata of one record with their summary.

    :param errata: Published errata first, then candidates.
    :param summary: Counts.
    """

    errata: tuple[ErratumInfo, ...]
    summary: ErrataSummary


_PUBLISHED_BUCKETS = ("verified", "reported", "rejected", "changed")

_BUCKET: dict[ApprovalStateCode, str] = {
    ApprovalStateCode.ACCEPTED: "verified",
    ApprovalStateCode.NOT_REQUIRED: "verified",
    ApprovalStateCode.REJECTED: "rejected",
    ApprovalStateCode.CHANGED_SINCE_ACCEPTANCE: "changed",
    ApprovalStateCode.PENDING: "reported",
    ApprovalStateCode.POLICY_MISSING: "reported",
}


def erratum_content(
    erratum: StoredErratum | None,
) -> ErratumContentInfo | None:
    """
    Convert stored erratum content for the API.

    :param erratum: Stored content, or ``None``.
    :returns: The content, or ``None``.
    """
    if erratum is None:
        return None
    return ErratumContentInfo(
        type=erratum.type,
        section=erratum.section,
        reported_by=erratum.reported_by,
        reported_date=erratum.reported_date,
        original_html=erratum.original_html,
        corrected_html=erratum.corrected_html,
        notes_html=erratum.notes_html,
    )


def _info(
    row: ErratumRow,
    policy: Policy | None,
    events: Sequence[DecisionEventView],
) -> ErratumInfo:
    """
    Build one :class:`ErratumInfo` with its own approval state.

    :param row: The erratum row.
    :param policy: The policy of the erratum's namespace, or ``None``.
    :param events: Decision events of the erratum's ADR.
    :returns: The value.
    """
    approvable = is_approvable(row)
    state = evaluate(
        policy, events, row.digest, approvable, draft=row.draft
    ).state
    content = row.erratum
    return ErratumInfo(
        namespace=row.namespace,
        adr_uuid=row.adr_uuid,
        kind=row.kind,
        ref=row.ref,
        source_id=row.source_id,
        project=row.project,
        path=row.path,
        title=row.title,
        type=content.type if content else None,
        section=content.section if content else None,
        reported_by=content.reported_by if content else None,
        reported_date=content.reported_date if content else None,
        original_html=content.original_html if content else None,
        corrected_html=content.corrected_html if content else "",
        notes_html=content.notes_html if content else None,
        approval_state=state,
        approvable=approvable,
        digest=row.digest,
        updated_at=row.updated_at,
        has_content=content is not None,
    )


def _bucket(item: ErratumInfo) -> str:
    """
    Pick the summary count of one erratum (module docstring).

    :param item: The erratum.
    :returns: The name of the :class:`ErrataSummary` count.
    """
    if item.approval_state is ApprovalStateCode.DRAFT:
        return "draft"
    if item.kind is RecordState.CANDIDATE:
        return "proposed"
    return _BUCKET[item.approval_state]


def _summary(errata: Iterable[ErratumInfo]) -> ErrataSummary:
    """
    Count errata for the top notice.

    :param errata: The record's errata.
    :returns: The counts.
    """
    counts = Counter(_bucket(item) for item in errata)
    published = {name: counts[name] for name in _PUBLISHED_BUCKETS}
    return ErrataSummary(
        total=sum(published.values()),
        proposed=counts["proposed"],
        draft=counts["draft"],
        **published,
    )


def build_errata(
    store: CatalogStore,
    rows: Sequence[ErratumRow],
    policy: Policy | None,
    *,
    visibility: Visibility,
) -> ErrataView:
    """
    Evaluate the approval state of each erratum and count them.

    :param store: Store of the caller's unit of work.
    :param rows: Erratum rows that belong to the viewed record.
    :param policy: The policy of the viewed record's namespace (errata
        never leave it), or ``None``.
    :param visibility: What the caller may see (for the decisions).
    :returns: The errata and their summary.
    """
    ids = {row.id for row in rows}
    events: dict[AdrId, list[DecisionEventView]] = defaultdict(list)
    for event in store.list_decisions_for(ids, visibility=visibility):
        events[event.adr_id].append(event.as_view())
    errata = tuple(_info(row, policy, events[row.id]) for row in rows)
    return ErrataView(errata=errata, summary=_summary(errata))
