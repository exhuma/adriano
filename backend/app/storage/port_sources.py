"""
Registrations and intake runs of a unit of work.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`SourceStore` only to compose
the store; services depend on :mod:`app.storage.port`.

The registration reads take the caller's
:class:`~app.domain.visibility.Visibility`; registrations are visible
only where it is ``full``. Not filtered: :meth:`SourceStore.find_intake_run`
(write side, scoped by one registration) and
:meth:`SourceStore.stored_namespaces` (namespace ids only, for system
callers that work across the whole catalog).

Public API: :class:`SourceStore`.
"""

import datetime
import uuid
from collections.abc import Sequence
from typing import Protocol

from app.domain.frontmatter import JsonValue
from app.domain.visibility import Visibility
from app.storage.intake_values import IntakeRun
from app.storage.values import (
    IntakeKind,
    IntakeStatus,
    PollStatus,
    Registration,
    RegistrationConfig,
)


class SourceStore(Protocol):
    """Registrations and intake runs of a unit of work."""

    def sync_registrations(
        self, registrations: Sequence[RegistrationConfig]
    ) -> None:
        """
        Make stored registrations match the configuration.

        Listed registrations are inserted or updated; an invalid one gets
        status ``disabled``, and a re-enabled one leaves ``disabled`` for
        ``never``. Registrations missing from the list are disabled,
        never deleted. A stored registration keeps its namespace: the
        namespace of a listed registration is only used when inserting.
        Callers that must not let the configuration and the database
        disagree pass the stored namespace for such a registration, see
        :func:`app.services.registrations.sync_registrations`.

        :param registrations: All configured registrations.
        """
        ...

    def get_registration(
        self, source_id: str, *, visibility: Visibility
    ) -> Registration | None:
        """
        Fetch one registration.

        :param source_id: Registration id.
        :param visibility: What the caller may see (``full`` only).
        :returns: The registration, or ``None`` (also when it is
            hidden).
        """
        ...

    def list_registrations(
        self, *, visibility: Visibility
    ) -> list[Registration]:
        """
        List the visible registrations, enabled or not, ordered by id.

        :param visibility: What the caller may see (``full`` only).
        :returns: The registrations.
        """
        ...

    def stored_namespaces(self) -> frozenset[str]:
        """
        List the namespaces of every stored registration.

        Every row of the catalog belongs to a registration, so these
        are all namespaces that hold data, configured or not. Only for
        system callers that work across the whole catalog (the
        registration sync, clearing removed registrations): they pass
        the result to :meth:`Visibility.internal
        <app.domain.visibility.Visibility.internal>`. It returns ids
        only and is not filtered by visibility.

        :returns: The namespace ids.
        """
        ...

    def update_poll_status(
        self,
        source_id: str,
        status: PollStatus,
        attempted_at: datetime.datetime,
        error: JsonValue = None,
    ) -> None:
        """
        Record the outcome of a poll.

        ``last_success_at`` is set to *attempted_at* only for
        :attr:`PollStatus.OK`.

        :param source_id: Registration id.
        :param status: Poll outcome.
        :param attempted_at: When the poll started.
        :param error: Error details, ``None`` on success.
        """
        ...

    def start_intake_run(
        self,
        source_id: str,
        kind: IntakeKind,
        *,
        identity: JsonValue = None,
        delivery_id: str | None = None,
    ) -> IntakeRun:
        """
        Record the start of an intake run.

        :param source_id: Registration id as requested.
        :param kind: Poll or push.
        :param identity: Who triggered the run (no secrets).
        :param delivery_id: Push delivery id, if any.
        :returns: The running run.
        :raises app.errors.DeliveryExistsError: If *delivery_id* was
            already used for *source_id*.
        """
        ...

    def finish_intake_run(
        self,
        run_id: uuid.UUID,
        status: IntakeStatus,
        *,
        counts: JsonValue = None,
        errors: JsonValue = None,
    ) -> IntakeRun:
        """
        Record the end of an intake run.

        :param run_id: Run id.
        :param status: Final status.
        :param counts: Outcome counters.
        :param errors: Error details.
        :returns: The finished run.
        :raises LookupError: If the run does not exist.
        """
        ...

    def find_intake_run(
        self, source_id: str, delivery_id: str
    ) -> IntakeRun | None:
        """
        Find the run of an earlier push delivery.

        Not filtered by visibility: only push intake of that
        registration calls it (write side).

        :param source_id: Registration id.
        :param delivery_id: Push delivery id.
        :returns: The run, or ``None``.
        """
        ...
