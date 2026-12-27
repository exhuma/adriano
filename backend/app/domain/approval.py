"""
Approval policy, approval-state evaluation and self-approval.

Approval evidence is scoped by the ADR (space and UUID) and the
content digest. The managers of each space choose its :class:`Policy`.
The caller passes the policy of the record's space and only the decision
events of one ADR; :func:`evaluate` then derives the state of the
record's **current digest**. Rules, applied in this order (storage
queries that filter by state must mirror them):

0. the content is a draft -> ``draft`` (no approval needed, and nobody
   can decide it; see :mod:`app.services.decisions`);
1. the space requires no approval -> ``not_required``;
2. the latest event for the current digest is ``accepted`` ->
   ``accepted`` (no approval needed);
3. the latest event for the current digest is ``rejected`` ->
   ``rejected`` (needs approval);
4. an ``accepted`` event exists for another digest ->
   ``changed_since_acceptance`` (needs approval);
5. otherwise -> ``pending`` (needs approval).

``approvable`` (see :func:`app.services.decisions.approval_blocker`)
does not change the state; it only controls
:attr:`ApprovalState.can_decide`. A record with bad encoding therefore
shows ``pending`` and cannot be decided.

Deciding needs a signed-in person with the permission to review;
:data:`NOT_SIGNED_IN_REASON` and :data:`NO_READ_REASON` say why
a caller cannot decide otherwise. Both name no reviewer, so they may be
shown to anyone.
"""

import datetime
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

#: Why an anonymous caller cannot decide.
NOT_SIGNED_IN_REASON = "not signed in: sign in as a reviewer to decide"

#: Why a caller without ``read`` on a space cannot decide there.
NO_READ_REASON = "no read access to this space; deciding needs read"


@dataclass(frozen=True, slots=True)
class Policy:
    """
    What a space decides about approval.

    :param required: Whether approval is required at all.
    :param allow_self_approval: Whether authors may decide their own
        records.
    """

    required: bool = True
    allow_self_approval: bool = False


class DecisionAction(StrEnum):
    """Formal decision recorded by a reviewer."""

    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class DecisionEventView:
    """
    The fields of a decision event needed for state evaluation.

    :param id: Stable event id.
    :param digest: Content digest string the decision applies to.
    :param action: Accepted or rejected.
    :param created_at: Server timestamp of the decision.
    """

    id: str
    digest: str
    action: DecisionAction
    created_at: datetime.datetime


class ApprovalStateCode(StrEnum):
    """The six approval states of a record's current content."""

    DRAFT = "draft"
    NOT_REQUIRED = "not_required"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CHANGED_SINCE_ACCEPTANCE = "changed_since_acceptance"
    PENDING = "pending"


@dataclass(frozen=True, slots=True)
class ApprovalState:
    """
    Evaluated approval state of a record's current digest.

    :param state: The state code.
    :param needs_approval: Whether the record belongs in the "Needs
        approval" filter.
    :param current_event: Latest decision for the current digest, if any.
    :param last_accepted: Latest acceptance for another digest, set for
        ``changed_since_acceptance``.
    :param can_decide: Whether a reviewer may record a decision now.
    """

    state: ApprovalStateCode
    needs_approval: bool
    current_event: DecisionEventView | None = None
    last_accepted: DecisionEventView | None = None
    can_decide: bool = False


def _latest(
    events: Iterable[DecisionEventView],
) -> DecisionEventView | None:
    """
    Pick the most recent event.

    :param events: Candidate events.
    :returns: The event with the greatest ``created_at`` (ties broken by
        id for determinism), or ``None``.
    """
    return max(events, key=lambda e: (e.created_at, e.id), default=None)


def evaluate(
    policy: Policy,
    identity_events: Iterable[DecisionEventView],
    current_digest: str,
    approvable: bool,
    *,
    draft: bool,
) -> ApprovalState:
    """
    Evaluate the approval state of a record's current digest.

    :param policy: The policy of the record's space.
    :param identity_events: All decision events of the record's ADR
        (any digest).
    :param current_digest: Digest string of the record's current content.
    :param approvable: Whether the content may be decided at all.
    :param draft: Whether the content is a draft.
    :returns: The state; see the module docstring for the rules.
    """
    if draft:
        return ApprovalState(ApprovalStateCode.DRAFT, False)
    if not policy.required:
        return ApprovalState(ApprovalStateCode.NOT_REQUIRED, False)
    events = list(identity_events)
    current = _latest(e for e in events if e.digest == current_digest)
    if current is not None:
        accepted = current.action is DecisionAction.ACCEPTED
        code = (
            ApprovalStateCode.ACCEPTED
            if accepted
            else ApprovalStateCode.REJECTED
        )
        return ApprovalState(code, not accepted, current_event=current)
    earlier = _latest(e for e in events if e.action is DecisionAction.ACCEPTED)
    if earlier is not None:
        return ApprovalState(
            ApprovalStateCode.CHANGED_SINCE_ACCEPTANCE,
            True,
            last_accepted=earlier,
            can_decide=approvable,
        )
    return ApprovalState(ApprovalStateCode.PENDING, True, can_decide=approvable)


def last_decided(
    identity_events: Iterable[DecisionEventView],
    *,
    exclude_digest: str | None = None,
) -> DecisionEventView | None:
    """
    Pick the default "from" revision for a diff.

    :param identity_events: All decision events of one ADR UUID.
    :param exclude_digest: Digest to ignore, typically the current one.
    :returns: The latest accepted event, else the latest rejected event,
        else ``None``.
    """
    events = [e for e in identity_events if e.digest != exclude_digest]
    accepted = _latest(e for e in events if e.action is DecisionAction.ACCEPTED)
    if accepted is not None:
        return accepted
    return _latest(e for e in events if e.action is DecisionAction.REJECTED)


def is_self_approval(
    policy: Policy, reviewer_email: str | None, author: str | None
) -> bool:
    """
    Tell whether a decision would be a forbidden self-approval.

    :param policy: The policy of the record's space.
    :param reviewer_email: The reviewer's verified email, if known.
    :param author: The record author (push request or commit author),
        if known.
    :returns: ``True`` when self-approval is disallowed and the
        verified email equals the author (case-insensitive).
    """
    if policy.allow_self_approval or not reviewer_email or not author:
        return False
    return reviewer_email.strip().casefold() == author.strip().casefold()
