"""
Value types of the approval decision log, crossing the storage port.

Plain frozen dataclasses, independent of any ORM; kept apart from
:mod:`app.storage.values` only to keep modules small. Import them
through :mod:`app.storage.port`, which re-exports them.

A decision to append (:class:`NewDecision`) always names its reviewer.
A stored one (:class:`DecisionEvent`) does not when it is read at the
published level of a public namespace (ADR 0028): the store returns
its reviewer, comment and provenance as ``None``. What they share, and
what the approval state is derived from, is :class:`DecisionFacts`.

Public API: :class:`DecisionFacts`, :class:`NewDecision`,
:class:`DecisionEvent`.
"""

import datetime
import uuid
from dataclasses import dataclass, field

from app.domain.approval import (
    DecisionAction,
    DecisionEventView,
)
from app.domain.identity import AdrId
from app.storage.values import JsonObject


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionFacts:
    """
    What every reader of a decision may know: which content, what, how.

    :param namespace: Namespace of the decided ADR.
    :param adr_uuid: UUID of the decided ADR.
    :param digest: Digest of the decided content.
    :param action: Accepted or rejected.
    :param policy_id: Applied policy id.
    :param policy_version: Applied policy version.
    """

    namespace: str
    adr_uuid: uuid.UUID
    digest: str
    action: DecisionAction
    policy_id: str
    policy_version: int

    @property
    def adr_id(self) -> AdrId:
        """
        The identity of the decided ADR.

        :returns: ``(namespace, adr_uuid)``.
        """
        return AdrId(self.namespace, self.adr_uuid)


@dataclass(frozen=True, slots=True, kw_only=True)
class NewDecision(DecisionFacts):
    """
    A decision to append.

    :param actor_issuer: Reviewer token issuer.
    :param actor_subject: Reviewer token subject.
    :param actor_display: Reviewer display name, if known.
    :param actor_email: Reviewer verified email, if known.
    :param comment: Optional reviewer comment.
    :param provenance: Historical snapshot of the decided row: kind,
        source, project, ref, path and source URL at decision time.
    """

    actor_issuer: str
    actor_subject: str
    actor_display: str | None
    actor_email: str | None
    comment: str | None
    provenance: JsonObject = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionEvent(DecisionFacts):
    """
    A stored, append-only decision event.

    The reviewer, the comment and the provenance are ``None`` when the
    event was read at the published level (see the module docstring);
    the state is derived without them (:meth:`as_view`).

    :param id: Stable event id.
    :param created_at: Server timestamp.
    :param actor_issuer: Reviewer token issuer; ``None`` when redacted.
    :param actor_subject: Reviewer token subject; ``None`` when
        redacted.
    :param actor_display: Reviewer display name, if known and not
        redacted.
    :param actor_email: Reviewer verified email, if known and not
        redacted.
    :param comment: Reviewer comment, if any and not redacted.
    :param provenance: Historical snapshot of the decided row; ``None``
        when redacted.
    """

    id: uuid.UUID
    created_at: datetime.datetime
    actor_issuer: str | None
    actor_subject: str | None
    actor_display: str | None
    actor_email: str | None
    comment: str | None
    provenance: JsonObject | None

    def as_view(self) -> DecisionEventView:
        """
        Convert to the domain view used by approval evaluation.

        :returns: The event view: id, digest, action and time only.
        """
        return DecisionEventView(
            id=str(self.id),
            digest=self.digest,
            action=self.action,
            created_at=self.created_at,
        )
