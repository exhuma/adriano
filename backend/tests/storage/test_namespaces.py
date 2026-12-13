"""
Integration tests: the same UUID in two namespaces is two ADRs.

Registration ``central`` is in namespace ``test``, ``remote`` (the
``second_namespace`` fixture) in ``second``. Rows written with the same
UUID, ref and content in both must never meet: published rows,
candidates, decisions, errata, links, search, facets, the not-indexed
list and the published-rows lock are all per namespace.
"""

import dataclasses
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import IntegrityError, OperationalError

from app.database import _make_engine_url
from app.domain.approval import DecisionAction
from app.domain.identity import AdrId
from app.domain.issues import IssueCode, error
from app.domain.values import Links, RecordKind
from app.storage.port import (
    MAX_PAGE_SIZE,
    IntakeKind,
    NewDecision,
    NotIndexedFilters,
    NotIndexedKey,
    NotIndexedWrite,
    RecordWrite,
    SearchFilters,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import database_url_for_tests, put_record

U1 = uuid.UUID("0b0c2f4e-1234-4abc-8def-0123456789ab")
U2 = uuid.UUID("1b0c2f4e-1234-4abc-8def-0123456789ab")
HERE, THERE = AdrId("test", U1), AdrId("second", U1)

pytestmark = pytest.mark.usefixtures("second_namespace")


def _accept(write: RecordWrite) -> NewDecision:
    """
    Build an acceptance of a write's digest in its namespace.

    :param write: The record write.
    :returns: The decision.
    """
    return NewDecision(
        namespace=write.namespace,
        adr_uuid=write.adr_uuid,
        digest=write.digest,
        action=DecisionAction.ACCEPTED,
        actor_issuer="iss",
        actor_subject="sub",
        actor_display=None,
        actor_email=None,
        comment=None,
        policy_id="global",
        policy_version=1,
    )


def _not_indexed(source_id: str, namespace: str) -> NotIndexedWrite:
    """
    Build a duplicate entry at one registration.

    :param source_id: Registration id.
    :param namespace: Its namespace.
    :returns: The entry.
    """
    return NotIndexedWrite(
        key=NotIndexedKey(source_id, "platform", "dup.md", "main"),
        namespace=namespace,
        origin=IntakeKind.POLL,
        reasons=(error(IssueCode.DUPLICATE_UUID, "held"),),
        holder_uuid=U1,
    )


def test_same_uuid_publishes_once_per_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure each namespace keeps its own published row, no move."""
    with provider.unit_of_work() as store:
        here = store.upsert_published(put_record(store, adr_uuid=U1))
        there = store.upsert_published(
            put_record(store, adr_uuid=U1, source_id="remote")
        )
        rows = (store.get_published(HERE), store.get_published(THERE))
        entries = store.list_published_entries("second", [U1, U2])
    assert here.created and there.created and not there.moved
    assert [row.source_id for row in rows if row] == ["central", "remote"]
    assert [entry.source_id for entry in entries] == ["remote"]


def test_same_uuid_and_ref_are_two_candidates(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure create-only candidates of one key never clash across."""
    with provider.unit_of_work() as store:
        store.create_candidate(put_record(store, adr_uuid=U1, ref="f"))
        there = store.create_candidate(
            put_record(store, adr_uuid=U1, ref="f", source_id="remote")
        )
        rows = store.list_records(THERE)
    assert there.created
    assert [(row.namespace, row.ref) for row in rows] == [("second", "f")]


def test_same_digest_is_decided_once_per_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure one content can be decided in each namespace separately."""
    with provider.unit_of_work() as store:
        here = put_record(store, adr_uuid=U1)
        there = dataclasses.replace(
            here, source_id="remote", namespace="second"
        )
        store.append_decision(_accept(here))
        store.append_decision(_accept(there))
        events = store.list_decisions(THERE)
        both = store.list_decisions_for([HERE, THERE])
    assert here.digest == there.digest
    assert [event.namespace for event in events] == ["second"]
    assert sorted(event.namespace for event in both) == ["second", "test"]


def test_record_must_match_its_registration_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure the composite key refuses a row in a foreign namespace."""
    with pytest.raises(IntegrityError), provider.unit_of_work() as store:
        write = put_record(store, adr_uuid=U1)
        store.upsert_published(dataclasses.replace(write, namespace="second"))


def test_errata_and_links_resolve_in_their_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure an erratum or link of one namespace never reaches another."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=U1, title="Here"))
        store.upsert_published(
            put_record(store, adr_uuid=U1, source_id="remote", title="There")
        )
        erratum = put_record(store, adr_uuid=U2, path="e.md")
        store.upsert_published(
            dataclasses.replace(
                erratum,
                record_kind=RecordKind.ERRATUM,
                links=Links(corrects=HERE),
            )
        )
        errata = (store.list_errata_for(HERE), store.list_errata_for(THERE))
        related = store.list_relationship_candidates(THERE, [THERE])
        titles = store.published_titles([HERE, THERE])
    assert [[row.id for row in rows] for rows in errata] == [
        [AdrId("test", U2)],
        [],
    ]
    assert related == []
    assert titles == {HERE: "Here", THERE: "There"}


def test_search_lists_each_namespace_and_filters(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure search keeps one hit per ADR and filters by namespace."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=U1))
        store.upsert_published(
            put_record(store, adr_uuid=U1, source_id="remote")
        )
        both = store.search(
            None, SearchFilters(), 1, MAX_PAGE_SIZE, policy=None
        )
        second = store.search(
            None,
            SearchFilters(namespaces=frozenset({"second"})),
            1,
            MAX_PAGE_SIZE,
            policy=None,
        )
        none = store.search(
            None,
            SearchFilters(namespaces=frozenset()),
            1,
            MAX_PAGE_SIZE,
            policy=None,
        )
    assert sorted(item.id for item in both.items) == [THERE, HERE]
    assert [item.id for item in second.items] == [THERE]
    assert none.total == 0


def test_facets_carry_the_namespace(provider: PostgresStoreProvider) -> None:
    """Ensure facet entries are grouped per namespace."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=U1))
        store.upsert_published(
            put_record(store, adr_uuid=U1, source_id="remote")
        )
        entries = store.list_facets()
    assert [(e.namespace, e.source_id, e.count) for e in entries] == [
        ("second", "remote", 1),
        ("test", "central", 1),
    ]


def test_not_indexed_entries_carry_and_filter_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure entries keep their namespace and the filter selects it."""
    with provider.unit_of_work() as store:
        store.put_not_indexed(_not_indexed("central", "test"))
        store.put_not_indexed(_not_indexed("remote", "second"))
        page = store.page_not_indexed(
            NotIndexedFilters(namespaces=frozenset({"second"})), 1, 10
        )
        everything = store.page_not_indexed(NotIndexedFilters(), 1, 10)
    assert [(e.namespace, e.holder_uuid) for e in page.items] == [
        ("second", U1)
    ]
    assert everything.total == 2


def test_not_indexed_entry_must_match_its_registration(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure an entry cannot claim another namespace than its source."""
    with pytest.raises(IntegrityError), provider.unit_of_work() as store:
        store.put_not_indexed(_not_indexed("central", "second"))


@pytest.fixture
def impatient(engine: Engine) -> Iterator[PostgresStoreProvider]:
    """
    Build a second provider whose lock waits time out after 200 ms.

    :param engine: Clean engine (ensures the schema exists).
    :returns: A provider on a separate engine.
    """
    other = create_engine(
        _make_engine_url(database_url_for_tests()),
        connect_args={"options": "-c lock_timeout=200"},
    )
    yield PostgresStoreProvider(other)
    other.dispose()


def test_published_lock_is_per_namespace(
    provider: PostgresStoreProvider, impatient: PostgresStoreProvider
) -> None:
    """Ensure the published-rows lock blocks only its own namespace."""
    with provider.unit_of_work() as store:
        store.lock_published("test")
        with impatient.unit_of_work() as other:
            other.lock_published("second")
        with pytest.raises(OperationalError, match="lock timeout"):
            with impatient.unit_of_work() as other:
                other.lock_published("test")
