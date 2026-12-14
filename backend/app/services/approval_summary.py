"""
Result types of the approval part of the record detail page.

Frozen dataclasses describing the approval state of one record:
policy, decision history, published/accepted divergence and competing
candidates. They carry no logic; :mod:`app.services.approval_view`
builds them. Divergence kinds (``divergence``, at most one):

- ``published_not_accepted`` -- the record is published, its current
  digest is not accepted, and another digest of the ADR was accepted.
- ``published_differs`` -- the record is a candidate and the ADR's
  published row holds different content.

Public API: :class:`RecordRef`, :class:`PolicySummary`,
:class:`DecisionProvenance`, :class:`DecisionSummary`,
:class:`DivergenceKind`, :class:`DivergenceInfo`,
:class:`CompetingCandidate`, :class:`ApprovalSummary`.
"""

import datetime
import uuid
from dataclasses import dataclass
from enum import StrEnum

from app.domain.approval import (
    ApprovalStateCode,
    DecisionAction,
    PolicyStatus,
)

__all__ = [
    "ApprovalSummary",
    "CompetingCandidate",
    "DecisionProvenance",
    "DecisionSummary",
    "DivergenceInfo",
    "DivergenceKind",
    "PolicySummary",
    "RecordRef",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class PolicySummary:
    """
    The approval policy of the record's namespace, or why it has none.

    :param status: Configured, missing or invalid.
    :param id: Policy id, when configured.
    :param version: Policy version, when configured.
    :param required: Whether approval is required, when configured.
    :param allow_self_approval: Whether authors may decide their own
        content, when configured.
    """

    status: PolicyStatus
    id: str | None
    version: int | None
    required: bool | None
    allow_self_approval: bool | None


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionProvenance:
    """
    The decided row as it was at decision time (historical snapshot).

    :param kind: ``published`` or ``candidate``.
    :param source_id: Registration id.
    :param project: Project path.
    :param ref: Branch/ref.
    :param path: File path.
    :param source_url: Link to the content at the source.
    """

    kind: str | None
    source_id: str | None
    project: str | None
    ref: str | None
    path: str | None
    source_url: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionSummary:
    """
    One append-only decision event of the ADR.

    The reviewer's email is not exposed to readers. At the published
    level (:attr:`ApprovalSummary.redacted`) the reviewer, the comment
    and the provenance are ``None``: the store never returned them.

    :param id: Stable event id.
    :param digest: Digest the decision applies to.
    :param current_digest: Whether *digest* is the viewed record's
        current digest.
    :param action: Accepted or rejected.
    :param actor_issuer: Reviewer token issuer; ``None`` when redacted.
    :param actor_subject: Reviewer token subject; ``None`` when
        redacted.
    :param actor_display: Reviewer display name, if known and not
        redacted.
    :param comment: Reviewer comment, if any and not redacted.
    :param policy_id: Applied policy id.
    :param policy_version: Applied policy version.
    :param provenance: The decided row at decision time; ``None`` when
        redacted.
    :param created_at: Server timestamp of the decision.
    """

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
    provenance: DecisionProvenance | None
    created_at: datetime.datetime


@dataclass(frozen=True, slots=True, order=True)
class RecordRef:
    """
    One row of an ADR, as other records point at it.

    :param namespace: The ADR's namespace.
    :param adr_uuid: The ADR's UUID.
    :param ref: Branch/ref of the row (the published row's ref for the
        published row).
    """

    namespace: str
    adr_uuid: uuid.UUID
    ref: str


class DivergenceKind(StrEnum):
    """Kinds of published/accepted divergence (module docstring)."""

    PUBLISHED_NOT_ACCEPTED = "published_not_accepted"
    PUBLISHED_DIFFERS = "published_differs"


@dataclass(frozen=True, slots=True, kw_only=True)
class DivergenceInfo:
    """
    Content divergence between the rows of one ADR.

    :param kind: Which divergence.
    :param other_digest: The accepted (or published) digest that
        differs from the current one.
    :param other_rows: The rows that currently hold *other_digest*
        (see the module docstring), sorted.
    :param other_accepted: Whether *other_digest* is accepted.
    :param message: Reader-facing explanation.
    """

    kind: DivergenceKind
    other_digest: str
    other_rows: tuple[RecordRef, ...]
    other_accepted: bool
    message: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CompetingCandidate:
    """
    Another candidate of the ADR with different content.

    :param namespace: The ADR's namespace.
    :param adr_uuid: The ADR's UUID (with :attr:`namespace` and
        :attr:`ref`, the candidate's key).
    :param ref: Branch/ref of the candidate.
    :param path: File path.
    :param digest: Its digest.
    :param approval_state: Approval state of its digest.
    :param approvable: Whether its content can be decided at all.
    """

    namespace: str
    adr_uuid: uuid.UUID
    ref: str
    path: str
    digest: str
    approval_state: ApprovalStateCode
    approvable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ApprovalSummary:
    """
    Approval state of a record's current content.

    :param state: The state code.
    :param needs_approval: Whether the record is in "Needs approval".
    :param digest: The current digest the state applies to.
    :param policy: The applicable policy summary.
    :param history: All decisions of this ADR, oldest first.
    :param approvable: Whether the content can be decided at all.
    :param approval_blocker: Why not, when not approvable.
    :param last_accepted_digest: Latest accepted other digest, set for
        ``changed_since_acceptance``.
    :param can_decide: Whether **the caller** may decide now.
    :param decide_blocked_code: Stable code when the caller cannot.
    :param decide_blocked_reason: Reader-facing reason when not.
    :param divergence: Published/accepted divergence, if any.
    :param competing_candidates: Other candidates of the ADR with
        different content.
    :param redacted: Whether the caller sees the record's namespace
        only at the published level: the history names no reviewer and
        holds no comment or provenance, and nobody decides.
    """

    state: ApprovalStateCode
    needs_approval: bool
    digest: str
    policy: PolicySummary
    history: tuple[DecisionSummary, ...]
    approvable: bool
    approval_blocker: str | None
    last_accepted_digest: str | None
    can_decide: bool
    decide_blocked_code: str | None
    decide_blocked_reason: str | None
    divergence: DivergenceInfo | None
    competing_candidates: tuple[CompetingCandidate, ...]
    redacted: bool
