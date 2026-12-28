"""
DB-neutral storage port of the catalog.

Services depend only on this module: the :class:`CatalogStoreProvider`
protocol hands out :class:`CatalogStore` instances bound to one unit of
work (one transaction). Everything crossing the port is a plain value
type from :mod:`app.storage.values` (re-exported here) or
:mod:`app.domain`; no ORM object leaks out.

Unit-of-work rules:

- :meth:`CatalogStoreProvider.unit_of_work` commits when the block exits
  normally and rolls back when it raises.
- Whoever writes rows of a space, a sync or a push, takes
  :meth:`CatalogStore.lock_space` first and holds it until the unit of
  work ends, because a UUID is unique across the sources of a space.
- **One access choke point.** Every read method takes the caller's
  :class:`~app.domain.visibility.Visibility` as a required keyword
  argument and filters by it in SQL, so a row the caller may not see
  never leaves the database. A guard test
  (``tests/storage/test_port_visibility_guard.py``) checks every method
  of :class:`CatalogStore`; the few exempt reads document why. System
  callers pass :meth:`Visibility.internal
  <app.domain.visibility.Visibility.internal>`.
- An ADR is identified by :class:`~app.domain.identity.AdrId`
  (space and UUID); every method that addresses an ADR takes one.
  The same UUID in another space is another ADR.
- Conflicts are reported with domain errors from :mod:`app.errors`
  (:class:`~app.errors.DecisionExistsError`,
  :class:`~app.errors.CandidateExistsError`); they leave the unit of
  work usable.

:class:`CatalogStore` is composed from one protocol per concern:
:mod:`app.storage.port_sources` (sources, push deliveries),
:mod:`app.storage.port_records` (revisions, records),
:mod:`app.storage.port_search`, :mod:`app.storage.port_approval` and
:mod:`app.storage.port_queue` (not-indexed list).
"""

from contextlib import AbstractContextManager
from typing import Protocol

from app.storage.approval_values import DecisionEvent, NewDecision
from app.storage.errata_values import StoredErratum
from app.storage.port_approval import ApprovalStore
from app.storage.port_queue import NotIndexedStore
from app.storage.port_records import RecordStore
from app.storage.port_search import SearchStore
from app.storage.port_sources import SourceStore
from app.storage.queue_values import (
    NotIndexedEntry,
    NotIndexedFilters,
    NotIndexedKey,
    NotIndexedPage,
    NotIndexedWrite,
)
from app.storage.search_values import (
    FacetEntry,
    SearchFilters,
    SearchItem,
    SearchPage,
    SearchQuery,
)
from app.storage.source_values import (
    PushTarget,
    SourceState,
    SyncActivity,
    SyncStatus,
)
from app.storage.values import (
    MAX_PAGE_SIZE,
    ChangeTokenEntry,
    ErratumRow,
    IntakeKind,
    JsonObject,
    Location,
    RecordState,
    RecordWrite,
    Revision,
    SearchSort,
    StoredRecord,
    UpsertResult,
)

__all__ = [
    "CatalogStore",
    "CatalogStoreProvider",
    "ChangeTokenEntry",
    "DecisionEvent",
    "ErratumRow",
    "FacetEntry",
    "IntakeKind",
    "JsonObject",
    "Location",
    "MAX_PAGE_SIZE",
    "NewDecision",
    "NotIndexedEntry",
    "NotIndexedFilters",
    "NotIndexedKey",
    "NotIndexedPage",
    "NotIndexedWrite",
    "PushTarget",
    "RecordState",
    "RecordWrite",
    "Revision",
    "SearchFilters",
    "SearchItem",
    "SearchPage",
    "SearchQuery",
    "SearchSort",
    "SourceState",
    "StoredErratum",
    "StoredRecord",
    "SyncActivity",
    "SyncStatus",
    "UpsertResult",
]


class CatalogStore(
    SourceStore,
    RecordStore,
    SearchStore,
    ApprovalStore,
    NotIndexedStore,
    Protocol,
):
    """Catalog operations inside one unit of work."""

    def savepoint(self) -> AbstractContextManager[object]:
        """
        Open a part of the unit of work that can fail on its own.

        :returns: A context manager; an error in it undoes what was
            written in it, and the unit of work can go on.
        """
        ...


class CatalogStoreProvider(Protocol):
    """Hands out :class:`CatalogStore` instances per unit of work."""

    def unit_of_work(self) -> AbstractContextManager[CatalogStore]:
        """
        Open a unit of work (one transaction).

        :returns: A context manager yielding the store; it commits on
            normal exit and rolls back on error.
        """
        ...
