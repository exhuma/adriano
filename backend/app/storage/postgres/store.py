"""
PostgreSQL implementation of the storage port.

:class:`PostgresStoreProvider` opens one
:class:`~sqlalchemy.orm.Session` per unit of work and yields a
:class:`PostgresCatalogStore` bound to it. The store
delegates each operation to a concern module
(:mod:`~app.storage.postgres.sources`,
:mod:`~app.storage.postgres.records`,
:mod:`~app.storage.postgres.record_sync`,
:mod:`~app.storage.postgres.record_listings`,
:mod:`~app.storage.postgres.errata`,
:mod:`~app.storage.postgres.search`,
:mod:`~app.storage.postgres.events`,
:mod:`~app.storage.postgres.queue`). All SQL uses bound parameters.

:meth:`PostgresCatalogStore.lock_space` uses
``pg_advisory_xact_lock(LOCK_SPACE, hashtext(space))``: the lock lives
exactly as long as the transaction, so it is released by commit or
rollback and works across processes and replicas. A sync brings a session
of its own, whose transaction belongs to the ``purveyor`` library.
"""

import datetime
import uuid
from collections.abc import Collection, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.approval import Policy
from app.domain.identity import AdrId
from app.domain.relationships import HiddenLink, RecordSummary
from app.domain.visibility import Visibility
from app.storage.port import (
    ChangeTokenEntry,
    DecisionEvent,
    ErratumRow,
    FacetEntry,
    IntakeKind,
    JsonObject,
    Location,
    NewDecision,
    NotIndexedEntry,
    NotIndexedFilters,
    NotIndexedKey,
    NotIndexedPage,
    NotIndexedWrite,
    PushTarget,
    RecordState,
    RecordWrite,
    Revision,
    SearchPage,
    SearchQuery,
    SourceState,
    StoredRecord,
    UpsertResult,
)
from app.storage.postgres import (
    errata,
    events,
    queue,
    record_listings,
    record_sync,
    records,
    search,
    sources,
)

#: First key of the two-key advisory lock of a space; keeps it apart from
#: any other advisory lock users of the database. Two spaces whose
#: ``hashtext`` collides only wait for each other, never wrong.
LOCK_SPACE = 0x4144_5201


class PostgresCatalogStore:
    """
    :class:`~app.storage.port.CatalogStore` bound to one session.

    See
    :class:`~app.storage.port.CatalogStore` for the operation contracts.

    :param session: The unit-of-work session (inside a transaction).
    """

    def __init__(self, session: Session) -> None:
        """:param session: The unit-of-work session."""
        self._session = session

    def lock_space(self, space: str) -> None:
        """See :meth:`app.storage.port.CatalogStore.lock_space`."""
        self._session.execute(
            select(func.pg_advisory_xact_lock(LOCK_SPACE, func.hashtext(space)))
        )

    def savepoint(self) -> AbstractContextManager[object]:
        """See :meth:`app.storage.port.CatalogStore.savepoint`."""
        return self._session.begin_nested()

    def list_sources(self, *, visibility: Visibility) -> list[SourceState]:
        """See :meth:`app.storage.port.CatalogStore.list_sources`."""
        return sources.list_sources(self._session, visibility)

    def get_source(
        self, source_id: uuid.UUID, *, visibility: Visibility
    ) -> SourceState | None:
        """See :meth:`app.storage.port.CatalogStore.get_source`."""
        return sources.get_source(self._session, source_id, visibility)

    def oldest_waiting_sync(self) -> datetime.datetime | None:
        """See :meth:`app.storage.port.CatalogStore.oldest_waiting_sync`."""
        return sources.oldest_waiting_sync(self._session)

    def find_delivery(
        self, source_id: uuid.UUID, delivery_id: str
    ) -> JsonObject | None:
        """See :meth:`app.storage.port.CatalogStore.find_delivery`."""
        return sources.find_delivery(self._session, source_id, delivery_id)

    def find_push_target(self, token_hash: str) -> PushTarget | None:
        """See :meth:`app.storage.port.CatalogStore.find_push_target`."""
        return sources.find_push_target(self._session, token_hash)

    def put_delivery(
        self, source_id: uuid.UUID, delivery_id: str, result: JsonObject
    ) -> None:
        """See :meth:`app.storage.port.CatalogStore.put_delivery`."""
        sources.put_delivery(self._session, source_id, delivery_id, result)

    def put_revision(self, digest: str, content: str) -> bool:
        """See :meth:`app.storage.port.CatalogStore.put_revision`."""
        return records.put_revision(self._session, digest, content)

    def get_revision(self, digest: str) -> Revision | None:
        """See :meth:`app.storage.port.CatalogStore.get_revision`."""
        return records.get_revision(self._session, digest)

    def upsert_published(self, record: RecordWrite) -> UpsertResult:
        """See :meth:`app.storage.port.CatalogStore.upsert_published`."""
        return records.upsert_record(
            self._session, record, RecordState.PUBLISHED
        )

    def upsert_candidate(self, record: RecordWrite) -> UpsertResult:
        """See :meth:`app.storage.port.CatalogStore.upsert_candidate`."""
        return records.upsert_record(
            self._session, record, RecordState.CANDIDATE
        )

    def create_candidate(self, record: RecordWrite) -> UpsertResult:
        """See :meth:`app.storage.port.CatalogStore.create_candidate`."""
        return records.create_candidate(self._session, record)

    def get_published(
        self, adr: AdrId, *, visibility: Visibility
    ) -> StoredRecord | None:
        """See :meth:`app.storage.port.CatalogStore.get_published`."""
        return records.get_record(
            self._session, adr, RecordState.PUBLISHED, None, visibility
        )

    def get_candidate(
        self, adr: AdrId, ref: str, *, visibility: Visibility
    ) -> StoredRecord | None:
        """See :meth:`app.storage.port.CatalogStore.get_candidate`."""
        return records.get_record(
            self._session, adr, RecordState.CANDIDATE, ref, visibility
        )

    def list_records(
        self, adr: AdrId, *, visibility: Visibility
    ) -> list[StoredRecord]:
        """See :meth:`app.storage.port.CatalogStore.list_records`."""
        return records.list_records(self._session, adr, visibility)

    def list_change_tokens(
        self, source_id: uuid.UUID
    ) -> list[ChangeTokenEntry]:
        """See :meth:`app.storage.port.CatalogStore.list_change_tokens`."""
        return record_sync.list_change_tokens(self._session, source_id)

    def list_published_entries(
        self,
        space: str,
        uuids: Collection[uuid.UUID],
        *,
        visibility: Visibility,
    ) -> list[ChangeTokenEntry]:
        """See :meth:`.CatalogStore.list_published_entries`."""
        return record_sync.list_published_entries(
            self._session, space, uuids, visibility
        )

    def delete_published(self, entries: Collection[ChangeTokenEntry]) -> int:
        """See :meth:`app.storage.port.CatalogStore.delete_published`."""
        return record_sync.delete_published(self._session, entries)

    def list_relationship_candidates(
        self,
        self_id: AdrId,
        link_targets: Collection[AdrId],
        *,
        visibility: Visibility,
    ) -> tuple[list[RecordSummary], list[HiddenLink]]:
        """See :meth:`.CatalogStore.list_relationship_candidates`."""
        return record_listings.list_relationship_candidates(
            self._session, self_id, link_targets, visibility
        )

    def list_errata_for(
        self, target: AdrId, *, visibility: Visibility
    ) -> list[ErratumRow]:
        """See :meth:`app.storage.port.CatalogStore.list_errata_for`."""
        return errata.list_errata_for(self._session, target, visibility)

    def published_titles(
        self, ids: Collection[AdrId], *, visibility: Visibility
    ) -> dict[AdrId, str]:
        """See :meth:`app.storage.port.CatalogStore.published_titles`."""
        return errata.published_titles(self._session, ids, visibility)

    def list_facets(self, *, visibility: Visibility) -> list[FacetEntry]:
        """See :meth:`app.storage.port.CatalogStore.list_facets`."""
        return record_listings.list_facets(self._session, visibility)

    def search(
        self,
        query: SearchQuery,
        *,
        policies: Mapping[str, Policy],
        visibility: Visibility,
    ) -> SearchPage:
        """See :meth:`app.storage.port.CatalogStore.search`."""
        return search.search(self._session, query, policies, visibility)

    def append_decision(self, decision: NewDecision) -> DecisionEvent:
        """See :meth:`app.storage.port.CatalogStore.append_decision`."""
        return events.append_decision(self._session, decision)

    def list_decisions(
        self, adr: AdrId, *, visibility: Visibility
    ) -> list[DecisionEvent]:
        """See :meth:`app.storage.port.CatalogStore.list_decisions`."""
        return events.list_decisions(self._session, adr, visibility)

    def list_decisions_for(
        self, ids: Collection[AdrId], *, visibility: Visibility
    ) -> list[DecisionEvent]:
        """See :meth:`.CatalogStore.list_decisions_for`."""
        return events.list_decisions_for(self._session, ids, visibility)

    def put_not_indexed(self, entry: NotIndexedWrite) -> None:
        """See :meth:`app.storage.port.CatalogStore.put_not_indexed`."""
        queue.put_not_indexed(self._session, entry)

    def list_not_indexed(
        self,
        *,
        origin: IntakeKind,
        visibility: Visibility,
    ) -> list[NotIndexedEntry]:
        """See :meth:`app.storage.port.CatalogStore.list_not_indexed`."""
        return queue.list_not_indexed(self._session, origin, visibility)

    def page_not_indexed(
        self,
        filters: NotIndexedFilters,
        page: int,
        page_size: int,
        *,
        visibility: Visibility,
    ) -> NotIndexedPage:
        """See :meth:`app.storage.port.CatalogStore.page_not_indexed`."""
        return queue.page_not_indexed(
            self._session, filters, page, page_size, visibility
        )

    def get_not_indexed(
        self, key: NotIndexedKey, *, visibility: Visibility
    ) -> NotIndexedEntry | None:
        """See :meth:`app.storage.port.CatalogStore.get_not_indexed`."""
        return queue.get_not_indexed(self._session, key, visibility)

    def count_not_indexed(
        self, *, visibility: Visibility
    ) -> dict[uuid.UUID, int]:
        """See :meth:`app.storage.port.CatalogStore.count_not_indexed`."""
        return queue.count_not_indexed(self._session, visibility)

    def clear_pushed_at(self, locations: Collection[Location]) -> int:
        """See :meth:`app.storage.port.CatalogStore.clear_pushed_at`."""
        return queue.clear_pushed_at(self._session, locations)

    def delete_not_indexed(self, keys: Collection[NotIndexedKey]) -> int:
        """See :meth:`app.storage.port.CatalogStore.delete_not_indexed`."""
        return queue.delete_not_indexed(self._session, keys)


class PostgresStoreProvider:
    """
    :class:`~app.storage.port.CatalogStoreProvider` over a database.

    :param sessions: Creates the sessions.
    """

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        """:param sessions: Creates the sessions."""
        self._sessions = sessions

    @contextmanager
    def unit_of_work(self) -> Iterator[PostgresCatalogStore]:
        """
        Open one session and transaction.

        :returns: A context manager yielding the store; commits on normal
            exit, rolls back on error.
        """
        with self._sessions.begin() as session:
            yield PostgresCatalogStore(session)
