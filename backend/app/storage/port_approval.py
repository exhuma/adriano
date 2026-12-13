"""
The approval decision log.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`ApprovalStore` only to compose
the store; services depend on :mod:`app.storage.port`.

Public API: :class:`ApprovalStore`.
"""

from collections.abc import Collection
from typing import Protocol

from app.domain.identity import AdrId
from app.storage.approval_values import DecisionEvent, NewDecision


class ApprovalStore(Protocol):
    """The approval decision log."""

    def append_decision(self, decision: NewDecision) -> DecisionEvent:
        """
        Append a decision event; the server sets id and timestamp.

        :param decision: The decision.
        :returns: The stored event.
        :raises app.errors.DecisionExistsError: If the ADR (namespace
            and UUID) already has a decision for the digest.
        """
        ...

    def list_decisions(self, adr: AdrId) -> list[DecisionEvent]:
        """
        List all decision events of an ADR, any digest.

        :param adr: The ADR's identity.
        :returns: Events, oldest first.
        """
        ...

    def list_decisions_for(self, ids: Collection[AdrId]) -> list[DecisionEvent]:
        """
        List all decision events of several ADRs in one query.

        :param ids: ADR identities.
        :returns: Events of all of them, oldest first; group them by
            :attr:`~app.storage.port.DecisionEvent.adr_id`.
        """
        ...
