"""
Approval part of the record detail page (read-only).

Builds :class:`ApprovalSummary` for one record from the other rows of
its ADR (same namespace and UUID), its decision events and the
approval policy of its namespace: the state of the current digest
(:func:`app.domain.approval.evaluate`), the policy summary, the full
decision history of the ADR (each event marked ``current_digest``),
divergence
between published and accepted/candidate content, competing
candidates, and whether **the caller** may decide now
(:func:`app.services.decisions.decision_blocker`, the same rules as the
decision endpoint).

At the published level of a public namespace (ADR 0028) the state is
derived exactly as for readers, from the digests, actions and times of
the events, but the history comes redacted from the store (no reviewer,
comment or provenance), the summary says so (``redacted``) and nobody
decides: an anonymous caller is told to sign in, a signed-in one that
deciding needs read. Neither reason, nor the policy summary, names a
reviewer user or role.

Divergence (``divergence``, at most one):

- ``published_not_accepted`` -- the record is published, its current
  digest is not accepted, and another digest of the ADR was accepted
  (typically an accepted candidate whose content differs from what was
  published). ``other_rows`` lists the rows (UUID and ref) that still
  hold that accepted digest (empty when none does any more).
- ``published_differs`` -- the record is a candidate and the ADR's
  published row holds different content (``other_rows``: the
  published row).

The result types live in :mod:`app.services.approval_summary`.

Public API: :class:`ApprovalViewer`, :func:`is_approvable`,
:func:`decision_summary`, :func:`build_approval`.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.catalog_config import PolicyConfig
from app.domain.approval import (
    NO_READ_REASON,
    NOT_SIGNED_IN_REASON,
    ApprovalStateCode,
    DecisionAction,
    DecisionEventView,
    Policy,
    evaluate,
)
from app.services.approval_summary import (
    ApprovalSummary,
    CompetingCandidate,
    DecisionProvenance,
    DecisionSummary,
    DivergenceInfo,
    DivergenceKind,
    PolicySummary,
    RecordRef,
)
from app.services.decisions import (
    Approvable,
    Reviewer,
    approval_blocker,
    decision_blocker,
)
from app.storage.port import (
    DecisionEvent,
    JsonObject,
    RecordState,
    StoredRecord,
)

__all__ = [
    "ApprovalViewer",
    "build_approval",
    "decision_summary",
    "is_approvable",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalViewer:
    """
    Who views a record's approval block, and how much they may see.

    :param reviewer: The signed-in caller; ``None`` when anonymous
        (then nobody can decide).
    :param full: Whether the caller sees the record's namespace fully;
        ``False`` at the published level, where the block is redacted
        and nobody decides.
    """

    reviewer: Reviewer | None
    full: bool


def is_approvable(record: Approvable) -> bool:
    """
    Tell whether a stored row's content may be decided at all.

    :param record: The row.
    :returns: ``True`` without encoding errors.
    """
    return approval_blocker(record) is None


def _policy_summary(config: PolicyConfig) -> PolicySummary:
    """Build :class:`PolicySummary` from the namespace's policy."""
    policy = config.policy
    return PolicySummary(
        status=config.status,
        id=policy.id if policy else None,
        version=policy.version if policy else None,
        required=policy.required if policy else None,
        allow_self_approval=policy.allow_self_approval if policy else None,
    )


def _text(value: object) -> str | None:
    """Return *value* if it is a string, else ``None``."""
    return value if isinstance(value, str) else None


def _provenance(raw: JsonObject | None) -> DecisionProvenance | None:
    """
    Read the snapshot of the decided row from an event's provenance.

    :param raw: The stored provenance; ``None`` when redacted.
    :returns: The snapshot, or ``None`` when redacted.
    """
    if raw is None:
        return None
    return DecisionProvenance(
        kind=_text(raw.get("kind")),
        source_id=_text(raw.get("source_id")),
        project=_text(raw.get("project")),
        ref=_text(raw.get("ref")),
        path=_text(raw.get("path")),
        source_url=_text(raw.get("source_url")),
    )


def decision_summary(
    event: DecisionEvent, current_digest: str
) -> DecisionSummary:
    """
    Convert a stored event for the API.

    :param event: The stored event; its reviewer, comment and
        provenance are ``None`` when it was read at the published level.
    :param current_digest: Digest of the viewed record.
    :returns: The summary, with ``None`` where the event was redacted.
    """
    return DecisionSummary(
        id=event.id,
        digest=event.digest,
        current_digest=event.digest == current_digest,
        action=event.action,
        actor_issuer=event.actor_issuer,
        actor_subject=event.actor_subject,
        actor_display=event.actor_display,
        comment=event.comment,
        policy_id=event.policy_id,
        policy_version=event.policy_version,
        provenance=_provenance(event.provenance),
        created_at=event.created_at,
    )


def _latest_accepted(
    views: Iterable[DecisionEventView], exclude_digest: str
) -> DecisionEventView | None:
    """Latest acceptance of a digest other than *exclude_digest*."""
    accepted = [
        v
        for v in views
        if v.action is DecisionAction.ACCEPTED and v.digest != exclude_digest
    ]
    return max(accepted, key=lambda v: (v.created_at, v.id), default=None)


def _divergence(
    record: StoredRecord,
    siblings: Sequence[StoredRecord],
    views: Sequence[DecisionEventView],
    state: ApprovalStateCode,
) -> DivergenceInfo | None:
    """Detect divergence as described in the module docstring."""
    accepted_digests = {
        v.digest for v in views if v.action is DecisionAction.ACCEPTED
    }
    if record.kind is RecordState.PUBLISHED:
        if state is ApprovalStateCode.ACCEPTED:
            return None
        accepted = _latest_accepted(views, record.digest)
        if accepted is None:
            return None
        return DivergenceInfo(
            kind=DivergenceKind.PUBLISHED_NOT_ACCEPTED,
            other_digest=accepted.digest,
            other_rows=tuple(
                sorted(
                    RecordRef(s.namespace, s.adr_uuid, s.ref)
                    for s in siblings
                    if s.digest == accepted.digest
                )
            ),
            other_accepted=True,
            message="a different revision of this ADR was accepted; the "
            "published content needs its own decision",
        )
    published = next(
        (s for s in siblings if s.kind is RecordState.PUBLISHED), None
    )
    if published is None or published.digest == record.digest:
        return None
    return DivergenceInfo(
        kind=DivergenceKind.PUBLISHED_DIFFERS,
        other_digest=published.digest,
        other_rows=(
            RecordRef(published.namespace, published.adr_uuid, published.ref),
        ),
        other_accepted=published.digest in accepted_digests,
        message="the published revision of this ADR differs from this "
        "candidate",
    )


def _competing(
    record: StoredRecord,
    siblings: Iterable[StoredRecord],
    policy: Policy | None,
    views: Sequence[DecisionEventView],
) -> tuple[CompetingCandidate, ...]:
    """List the ADR's other candidates with different content."""
    return tuple(
        _competing_candidate(s, policy, views)
        for s in siblings
        if s.kind is RecordState.CANDIDATE
        and not s.is_row(record)
        and s.digest != record.digest
    )


def _competing_candidate(
    sibling: StoredRecord,
    policy: Policy | None,
    views: Sequence[DecisionEventView],
) -> CompetingCandidate:
    """Build one :class:`CompetingCandidate` with its state."""
    approvable = is_approvable(sibling)
    return CompetingCandidate(
        namespace=sibling.namespace,
        adr_uuid=sibling.adr_uuid,
        ref=sibling.ref,
        path=sibling.path,
        digest=sibling.digest,
        approval_state=evaluate(
            policy, views, sibling.digest, approvable, draft=sibling.draft
        ).state,
        approvable=approvable,
    )


def _caller_blocker(
    record: StoredRecord,
    events: Sequence[DecisionEvent],
    policy: PolicyConfig,
    viewer: ApprovalViewer,
) -> tuple[str | None, str | None]:
    """
    Tell why the caller cannot decide now.

    The first check mirrors the decision endpoint, which looks the
    record up with read access only: at the published level the caller
    is refused before the policy is consulted, so a reviewer the policy
    lists still cannot decide, and the reason names no reviewer.

    :param record: The viewed record.
    :param events: Every decision event of its ADR.
    :param policy: The policy of its namespace.
    :param viewer: The caller and how much they see.
    :returns: ``(code, reason)``, both ``None`` when the caller can.
    """
    reviewer = viewer.reviewer
    if reviewer is None:
        return "anonymous", NOT_SIGNED_IN_REASON
    if not viewer.full:
        return "not_eligible", NO_READ_REASON
    blocker = decision_blocker(record, events, policy, reviewer)
    if blocker is None:
        return None, None
    return blocker.code, blocker.message


def build_approval(
    *,
    record: StoredRecord,
    siblings: Sequence[StoredRecord],
    events: Sequence[DecisionEvent],
    policy: PolicyConfig,
    viewer: ApprovalViewer,
) -> ApprovalSummary:
    """
    Build the approval summary of one record for one caller.

    :param record: The viewed record.
    :param siblings: Every row of its ADR (including itself) the caller
        may see.
    :param events: Every decision event of its ADR, as the caller may
        see them (redacted at the published level).
    :param policy: The approval policy of the record's namespace, or
        why it has none.
    :param viewer: The caller and how much they see.
    :returns: The summary.
    """
    views = [event.as_view() for event in events]
    blocker_reason = approval_blocker(record)
    state = evaluate(
        policy.policy,
        views,
        record.digest,
        blocker_reason is None,
        draft=record.draft,
    )
    code, reason = _caller_blocker(record, events, policy, viewer)
    return ApprovalSummary(
        state=state.state,
        needs_approval=state.needs_approval,
        digest=record.digest,
        policy=_policy_summary(policy),
        history=tuple(decision_summary(e, record.digest) for e in events),
        approvable=blocker_reason is None,
        approval_blocker=blocker_reason,
        last_accepted_digest=(
            state.last_accepted.digest if state.last_accepted else None
        ),
        can_decide=code is None,
        decide_blocked_code=code,
        decide_blocked_reason=reason,
        divergence=_divergence(record, siblings, views, state.state),
        competing_candidates=_competing(record, siblings, policy.policy, views),
        redacted=not viewer.full,
    )
