"""
PostgreSQL implementation of the storage port.

:class:`PostgresStoreProvider` is constructed at the composition root
with an engine; it opens one :class:`~sqlalchemy.orm.Session` per unit
of work and yields a :class:`PostgresCatalogStore` bound to it. The
store delegates each operation to a concern module
(:mod:`~app.storage.postgres.registrations`,
:mod:`~app.storage.postgres.records`,
:mod:`~app.storage.postgres.record_sync`,
:mod:`~app.storage.postgres.record_listings`,
:mod:`~app.storage.postgres.errata`,
:mod:`~app.storage.postgres.search`,
:mod:`~app.storage.postgres.events`,
:mod:`~app.storage.postgres.queue`). All SQL uses bound parameters.

Registration locks use ``pg_advisory_xact_lock(LOCK_NAMESPACE,
hashtext(source_id))``: the lock lives exactly as long as the
transaction, so it is released by commit or rollback and works across
processes and replicas. :meth:`PostgresCatalogStore.lock_published`
takes the same kind of lock per namespace,
``pg_advisory_xact_lock(PUBLISHED_LOCK_NAMESPACE, hashtext(namespace))``,
and :meth:`PostgresCatalogStore.sync_registrations` one per synced
namespace, ``pg_advisory_xact_lock(SYNC_LOCK_NAMESPACE,
hashtext(namespace))``.

Public API: :data:`LOCK_NAMESPACE`, :data:`PUBLISHED_LOCK_NAMESPACE`,
:data:`SYNC_LOCK_NAMESPACE`, :class:`PostgresCatalogStore`,
:class:`PostgresStoreProvider`.
"""

import datetime
import uuid
from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.approval import Policy
from app.domain.frontmatter import JsonValue
from app.domain.identity import AdrId
from app.domain.relationships import HiddenLink, RecordSummary
from app.domain.visibility import Visibility
from app.storage.port import (
    ChangeTokenEntry,
    DecisionEvent,
    ErratumRow,
    FacetEntry,
    IntakeKind,
    IntakeRun,
    IntakeStatus,
    Location,
    NewDecision,
    NotIndexedEntry,
    NotIndexedFilters,
    NotIndexedKey,
    NotIndexedPage,
    NotIndexedWrite,
    PollStatus,
    RecordState,
    RecordWrite,
    Registration,
    RegistrationConfig,
    Revision,
    SearchPage,
    SearchQuery,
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
)
from app.storage.postgres import registrations as registration_sql

#: First key of the two-key advisory lock; keeps registration locks
#: apart from any other advisory lock users of the database.
LOCK_NAMESPACE = 0x4144_5201

#: First key of the per-namespace published-rows locks. A key space of
#: its own keeps them from colliding with registration locks, which a
#: poll holds while it takes one of these. Two namespaces whose
#: ``hashtext`` collides only wait for each other, never wrong.
PUBLISHED_LOCK_NAMESPACE = 0x4144_5202

#: First key of the per-namespace registration-sync locks, so two
#: syncs of one namespace never interleave. A ``hashtext`` collision
#: only makes two short syncs wait for each other.
SYNC_LOCK_NAMESPACE = 0x4144_5203


class PostgresCatalogStore:
    """
    :class:`~app.storage.port.CatalogStore` bound to one session.

    Instances are created by :class:`PostgresStoreProvider` only; see
    :class:`~app.storage.port.CatalogStore` for the operation contracts.

    :param session: The unit-of-work session (inside a transaction).
    """

    def __init__(self, session: Session) -> None:
        """:param session: The unit-of-work session."""
        self._session = session

    def _xact_lock(self, space: int, key: str) -> None:
        """
        Take a transaction-scoped two-key advisory lock.

        :param space: First key, one of the ``*_NAMESPACE`` constants.
        :param key: Text hashed into the second key.
        """
        self._session.execute(
            select(func.pg_advisory_xact_lock(space, func.hashtext(key)))
        )

    def acquire_registration_lock(self, source_id: str) -> None:
        """
        Take the registration's transaction-scoped advisory lock.

        :param source_id: Registration id.
        """
        self._xact_lock(LOCK_NAMESPACE, source_id)

    def sync_registrations(
        self, namespace: str, registrations: Sequence[RegistrationConfig]
    ) -> None:
        """See :meth:`app.storage.port.CatalogStore.sync_registrations`."""
        self._xact_lock(SYNC_LOCK_NAMESPACE, namespace)
        registration_sql.sync_registrations(
            self._session, namespace, registrations
        )

    def registration_namespaces(self, ids: Collection[str]) -> dict[str, str]:
        """See :meth:`.CatalogStore.registration_namespaces`."""
        return registration_sql.registration_namespaces(self._session, ids)

    def get_registration(
        self, source_id: str, *, visibility: Visibility
    ) -> Registration | None:
        """See :meth:`app.storage.port.CatalogStore.get_registration`."""
        return registration_sql.get_registration(
            self._session, source_id, visibility
        )

    def list_registrations(
        self, *, visibility: Visibility
    ) -> list[Registration]:
        """See :meth:`app.storage.port.CatalogStore.list_registrations`."""
        return registration_sql.list_registrations(self._session, visibility)

    def stored_namespaces(self) -> frozenset[str]:
        """See :meth:`app.storage.port.CatalogStore.stored_namespaces`."""
        return registration_sql.stored_namespaces(self._session)

    def update_poll_status(
        self,
        source_id: str,
        status: PollStatus,
        attempted_at: datetime.datetime,
        error: JsonValue = None,
    ) -> None:
        """See :meth:`app.storage.port.CatalogStore.update_poll_status`."""
        registration_sql.update_poll_status(
            self._session, source_id, status, attempted_at, error
        )

    def put_revision(self, digest: str, content: str) -> bool:
        """See :meth:`app.storage.port.CatalogStore.put_revision`."""
        return records.put_revision(self._session, digest, content)

    def get_revision(self, digest: str) -> Revision | None:
        """See :meth:`app.storage.port.CatalogStore.get_revision`."""
        return records.get_revision(self._session, digest)

    def lock_published(self, namespace: str) -> None:
        """See :meth:`app.storage.port.CatalogStore.lock_published`."""
        self._xact_lock(PUBLISHED_LOCK_NAMESPACE, namespace)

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
        self, source_id: str, project: str | None = None
    ) -> list[ChangeTokenEntry]:
        """See :meth:`app.storage.port.CatalogStore.list_change_tokens`."""
        return record_sync.list_change_tokens(self._session, source_id, project)

    def list_published_entries(
        self,
        namespace: str,
        uuids: Collection[uuid.UUID],
        *,
        visibility: Visibility,
    ) -> list[ChangeTokenEntry]:
        """See :meth:`.CatalogStore.list_published_entries`."""
        return record_sync.list_published_entries(
            self._session, namespace, uuids, visibility
        )

    def set_change_token(
        self, entry: ChangeTokenEntry, change_token: str | None
    ) -> bool:
        """See :meth:`app.storage.port.CatalogStore.set_change_token`."""
        return record_sync.set_change_token(self._session, entry, change_token)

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
        policies: Mapping[str, Policy | None],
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
        source_id: str | None = None,
        origin: IntakeKind | None = None,
        *,
        visibility: Visibility,
    ) -> list[NotIndexedEntry]:
        """See :meth:`app.storage.port.CatalogStore.list_not_indexed`."""
        return queue.list_not_indexed(
            self._session, source_id, origin, visibility
        )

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

    def count_not_indexed(self, *, visibility: Visibility) -> dict[str, int]:
        """See :meth:`app.storage.port.CatalogStore.count_not_indexed`."""
        return queue.count_not_indexed(self._session, visibility)

    def clear_pushed_at(self, locations: Collection[Location]) -> int:
        """See :meth:`app.storage.port.CatalogStore.clear_pushed_at`."""
        return queue.clear_pushed_at(self._session, locations)

    def delete_not_indexed(self, keys: Collection[NotIndexedKey]) -> int:
        """See :meth:`app.storage.port.CatalogStore.delete_not_indexed`."""
        return queue.delete_not_indexed(self._session, keys)

    def start_intake_run(
        self,
        source_id: str,
        kind: IntakeKind,
        *,
        identity: JsonValue = None,
        delivery_id: str | None = None,
    ) -> IntakeRun:
        """See :meth:`app.storage.port.CatalogStore.start_intake_run`."""
        return events.start_intake_run(
            self._session, source_id, kind, identity, delivery_id
        )

    def finish_intake_run(
        self,
        run_id: uuid.UUID,
        status: IntakeStatus,
        *,
        counts: JsonValue = None,
        errors: JsonValue = None,
    ) -> IntakeRun:
        """See :meth:`app.storage.port.CatalogStore.finish_intake_run`."""
        return events.finish_intake_run(
            self._session, run_id, status, counts, errors
        )

    def find_intake_run(
        self, source_id: str, delivery_id: str
    ) -> IntakeRun | None:
        """See :meth:`app.storage.port.CatalogStore.find_intake_run`."""
        return events.find_intake_run(self._session, source_id, delivery_id)


class PostgresStoreProvider:
    """
    :class:`~app.storage.port.CatalogStoreProvider` over an engine.

    :param engine: SQLAlchemy engine for the catalog database.
    """

    def __init__(self, engine: Engine) -> None:
        """:param engine: SQLAlchemy engine for the catalog database."""
        self._sessions = sessionmaker(
            bind=engine, autoflush=False, expire_on_commit=False
        )

    @contextmanager
    def unit_of_work(self) -> Iterator[PostgresCatalogStore]:
        """
        Open one session and transaction.

        :returns: A context manager yielding the store; commits on normal
            exit, rolls back on error.
        """
        with self._sessions() as session, session.begin():
            yield PostgresCatalogStore(session)

    @contextmanager
    def lock_registration(
        self, source_id: str
    ) -> Iterator[PostgresCatalogStore]:
        """
        Open a unit of work holding the registration's advisory lock.

        :param source_id: Registration id.
        :returns: A context manager yielding the store.
        """
        with self.unit_of_work() as store:
            store.acquire_registration_lock(source_id)
            yield store
