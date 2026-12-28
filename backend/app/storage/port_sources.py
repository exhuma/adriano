"""
Sources and push deliveries of a unit of work.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`SourceStore` only to compose
the store; services depend on :mod:`app.storage.port`.

The source reads take the caller's
:class:`~app.domain.visibility.Visibility`; sources are visible only
where it is ``full``. Managers change them through the ``purveyor``
library (:mod:`app.spaces`). Not filtered:
:meth:`SourceStore.find_push_target` and
:meth:`SourceStore.find_delivery` (write side, scoped by a push token)
and :meth:`SourceStore.oldest_waiting_sync` (a time only, for the health
check).
"""

import datetime
import uuid
from typing import Protocol

from app.domain.visibility import Visibility
from app.storage.source_values import PushTarget, SourceState
from app.storage.values import JsonObject


class SourceStore(Protocol):
    """Sources and push deliveries of a unit of work."""

    def list_sources(self, *, visibility: Visibility) -> list[SourceState]:
        """
        List the visible sources.

        :param visibility: What the caller may see (``full`` only).
        :returns: The sources by space, each space in its own order.
        """
        ...

    def get_source(
        self, source_id: uuid.UUID, *, visibility: Visibility
    ) -> SourceState | None:
        """
        Fetch one source.

        :param source_id: Id of the source.
        :param visibility: What the caller may see (``full`` only).
        :returns: The source, or ``None`` (also when it is hidden).
        """
        ...

    def oldest_waiting_sync(self) -> datetime.datetime | None:
        """
        Tell since when a sync has been waiting for a runner.

        :returns: When the oldest one was asked for; ``None`` if none
            is waiting.
        """
        ...

    def find_push_target(self, token_hash: str) -> PushTarget | None:
        """
        Find the source a push token belongs to, and note its use.

        Not filtered by visibility: the token is what gives access.
        The source cannot be removed before the unit of work ends.

        :param token_hash: Hash of the token.
        :returns: The source, or ``None`` for an unknown token.
        """
        ...

    def find_delivery(
        self, source_id: uuid.UUID, delivery_id: str
    ) -> JsonObject | None:
        """
        Find the answer to an earlier push with the same delivery id.

        Not filtered by visibility: only a push to that source calls it.

        :param source_id: Id of the source.
        :param delivery_id: The delivery id of the push.
        :returns: The answer, or ``None`` for a new delivery.
        """
        ...

    def put_delivery(
        self, source_id: uuid.UUID, delivery_id: str, result: JsonObject
    ) -> None:
        """
        Keep the answer to an accepted push.

        :param source_id: Id of the source.
        :param delivery_id: The delivery id of the push; new for the
            source (checked under the lock of the space).
        :param result: The answer.
        """
        ...
