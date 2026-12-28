"""
The approval decision log.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`ApprovalStore` only to compose
the store; services depend on :mod:`app.storage.port`.

Both reads take the caller's :class:`~app.domain.visibility.Visibility`.
Decisions are visible where it is ``full``, and for the published ADRs
of the spaces it shows at the ``published`` level. There the
outcome is public but who decided and why is not: the store returns
the reviewer, the comment and the provenance as ``None`` (ADR 0028).
"""

from collections.abc import Collection
from typing import Protocol

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.storage.approval_values import DecisionEvent, NewDecision


class ApprovalStore(Protocol):
    """The approval decision log."""

    def append_decision(self, decision: NewDecision) -> DecisionEvent:
        """
        Append a decision event; the server sets id and timestamp.

        :param decision: The decision.
        :returns: The stored event.
        :raises app.errors.DecisionExistsError: If the ADR (space
            and UUID) already has a decision for the digest.
        :raises app.errors.UnknownOrHiddenError: If the space has been
            deleted meanwhile.
        """
        ...

    def list_decisions(
        self, adr: AdrId, *, visibility: Visibility
    ) -> list[DecisionEvent]:
        """
        List all decision events of an ADR, any digest.

        :param adr: The ADR's identity.
        :param visibility: What the caller may see; at the published
            level the events come redacted (module docstring).
        :returns: Events, oldest first; none for a hidden space or
            an ADR without a published row at the published level.
        """
        ...

    def list_decisions_for(
        self, ids: Collection[AdrId], *, visibility: Visibility
    ) -> list[DecisionEvent]:
        """
        List all decision events of several ADRs in one query.

        :param ids: ADR identities.
        :param visibility: What the caller may see; at the published
            level the events come redacted (module docstring).
        :returns: Events of the visible ones, oldest first; group them
            by :attr:`~app.storage.port.DecisionEvent.adr_id`.
        """
        ...
