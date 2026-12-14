"""
Deny paths of the storage port: a hidden namespace never leaves SQL.

Namespace ``second`` (registration ``remote``) holds one row of every
kind a read can return: a published ADR with a candidate, a published
erratum, a candidate-only draft, a decision, a Not indexed entry and
the registration itself. Each read in :data:`READS` returns what it
reveals of ``second``:

- full visibility of ``second`` sees it (the control that keeps the
  deny tests honest);
- visibility of ``test`` only, and an empty visibility, see nothing;
- published-only visibility of ``second`` sees published record rows
  only, and the decisions on them, which come redacted
  (``test_decision_redaction.py``).

The one deliberate exception, rows of ``second`` that update or
obsolete a visible record, comes back redacted
(:func:`test_hidden_linkers_are_redacted`) and never serves as a link
target (:func:`test_redacted_linker_is_never_a_link_target`).
"""

import dataclasses
import uuid
from collections.abc import Callable, Iterable
from typing import Protocol

import pytest

from app.domain.identity import AdrId
from app.domain.issues import IssueCode, error
from app.domain.relationships import HiddenLink, InboundType
from app.domain.values import Links, RecordKind
from app.domain.visibility import Visibility
from app.services.record_relationships import build_relationships
from app.storage.port import (
    MAX_PAGE_SIZE,
    CatalogStore,
    IntakeKind,
    NotIndexedFilters,
    NotIndexedKey,
    NotIndexedWrite,
    RecordState,
    SearchFilters,
    SearchQuery,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import accepted_decision, put_record

SECOND = "second"
U1 = uuid.UUID("5ec0d000-0000-4000-8000-000000000001")
U2 = uuid.UUID("5ec0d000-0000-4000-8000-000000000002")
U3 = uuid.UUID("5ec0d000-0000-4000-8000-000000000003")
U4 = uuid.UUID("5ec0d000-0000-4000-8000-000000000004")
U5 = uuid.UUID("5ec0d000-0000-4000-8000-000000000005")
CANARY = AdrId(SECOND, U1)
DRAFT = AdrId(SECOND, U3)
KEY = NotIndexedKey("remote", "platform", "dup.md", "main")

FULL = Visibility.internal([SECOND])
PUBLISHED_ONLY = Visibility(published=frozenset({SECOND}))

pytestmark = pytest.mark.usefixtures("second_namespace")

Read = Callable[[CatalogStore, Visibility], list[object]]


class _Namespaced(Protocol):
    """A row that names its namespace."""

    @property
    def namespace(self) -> str:
        """The row's namespace."""
        ...


def _one(row: object | None) -> list[object]:
    """
    Wrap an optional row as a list.

    :param row: The row or ``None``.
    :returns: The row in a list, or an empty list.
    """
    return [] if row is None else [row]


def _of_second(rows: Iterable[_Namespaced]) -> list[object]:
    """
    Keep the rows of namespace ``second``.

    :param rows: Rows with a ``namespace`` attribute.
    :returns: The rows of ``second``.
    """
    return [row for row in rows if row.namespace == SECOND]


def _search(filters: SearchFilters) -> Read:
    """
    Build a read that searches with *filters*.

    :param filters: Search filters.
    :returns: The read.
    """

    def read(store: CatalogStore, visibility: Visibility) -> list[object]:
        query = SearchQuery(filters=filters, page=1, page_size=MAX_PAGE_SIZE)
        page = store.search(query, policies={}, visibility=visibility)
        return _of_second(page.items)

    return read


#: Every read of the port that takes a visibility, by name.
READS: dict[str, Read] = {
    "get_published": lambda s, v: _one(s.get_published(CANARY, visibility=v)),
    "get_candidate": lambda s, v: _one(
        s.get_candidate(CANARY, "feature", visibility=v)
    ),
    "list_records": lambda s, v: list(s.list_records(CANARY, visibility=v)),
    "list_published_entries": lambda s, v: list(
        s.list_published_entries(SECOND, [U1, U2], visibility=v)
    ),
    "list_relationship_candidates": lambda s, v: [
        found
        for part in s.list_relationship_candidates(
            DRAFT, [CANARY], visibility=v
        )
        for found in part
    ],
    "list_errata_for": lambda s, v: list(
        s.list_errata_for(CANARY, visibility=v)
    ),
    "published_titles": lambda s, v: list(
        s.published_titles([CANARY], visibility=v)
    ),
    "list_facets": lambda s, v: _of_second(s.list_facets(visibility=v)),
    "search": _search(SearchFilters()),
    "search_in_second": _search(SearchFilters(namespaces=frozenset({SECOND}))),
    "list_decisions": lambda s, v: list(s.list_decisions(CANARY, visibility=v)),
    "list_decisions_for": lambda s, v: list(
        s.list_decisions_for([CANARY, DRAFT], visibility=v)
    ),
    "list_not_indexed": lambda s, v: _of_second(
        s.list_not_indexed(visibility=v)
    ),
    "page_not_indexed": lambda s, v: _of_second(
        s.page_not_indexed(NotIndexedFilters(), 1, 10, visibility=v).items
    ),
    "get_not_indexed": lambda s, v: _one(s.get_not_indexed(KEY, visibility=v)),
    "count_not_indexed": lambda s, v: [
        source
        for source in s.count_not_indexed(visibility=v)
        if source == "remote"
    ],
    "get_registration": lambda s, v: _one(
        s.get_registration("remote", visibility=v)
    ),
    "list_registrations": lambda s, v: _of_second(
        s.list_registrations(visibility=v)
    ),
}

#: Reads that return published record rows, or the decisions on them
#: (redacted), which published-only visibility reveals; every other read
#: stays empty for it.
PUBLISHED_READS = frozenset(
    {
        "get_published",
        "list_records",
        "list_published_entries",
        "list_relationship_candidates",
        "list_errata_for",
        "published_titles",
        "list_facets",
        "search",
        "search_in_second",
        "list_decisions",
        "list_decisions_for",
    }
)


@pytest.fixture
def canaries(provider: PostgresStoreProvider) -> PostgresStoreProvider:
    """
    Store one row of every kind in namespace ``second``.

    :param provider: Store provider on the clean test database.
    :returns: The provider.
    """
    with provider.unit_of_work() as store:
        published = put_record(
            store, source_id="remote", adr_uuid=U1, title="Canary"
        )
        store.upsert_published(published)
        store.upsert_candidate(
            put_record(store, source_id="remote", adr_uuid=U1, ref="feature")
        )
        erratum = put_record(
            store, source_id="remote", adr_uuid=U2, path="e.md"
        )
        store.upsert_published(
            dataclasses.replace(
                erratum,
                record_kind=RecordKind.ERRATUM,
                links=Links(corrects=CANARY),
            )
        )
        store.upsert_candidate(
            put_record(
                store, source_id="remote", adr_uuid=U3, path="d.md", ref="d"
            )
        )
        store.append_decision(accepted_decision(published))
        store.put_not_indexed(
            NotIndexedWrite(
                key=KEY,
                namespace=SECOND,
                origin=IntakeKind.POLL,
                reasons=(error(IssueCode.DUPLICATE_UUID, "held"),),
                holder_uuid=U1,
            )
        )
    return provider


def reveal(
    provider: PostgresStoreProvider, name: str, visibility: Visibility
) -> list[object]:
    """
    Run one read and return what it reveals of ``second``.

    :param provider: Store provider.
    :param name: Key of :data:`READS`.
    :param visibility: The caller's visibility.
    :returns: The revealed rows.
    """
    with provider.unit_of_work() as store:
        return READS[name](store, visibility)


@pytest.mark.parametrize("name", sorted(READS))
def test_full_visibility_sees_the_canary(
    canaries: PostgresStoreProvider, name: str
) -> None:
    """Ensure every read finds the stored row (control for the denials)."""
    revealed = reveal(canaries, name, FULL)

    assert revealed


@pytest.mark.parametrize(
    "visibility",
    [Visibility.internal(["test"]), Visibility()],
    ids=["other-namespace", "empty"],
)
@pytest.mark.parametrize("name", sorted(READS))
def test_hidden_namespace_reveals_nothing(
    canaries: PostgresStoreProvider, name: str, visibility: Visibility
) -> None:
    """Ensure no read returns a row of a namespace the caller cannot see."""
    revealed = reveal(canaries, name, visibility)

    assert revealed == []


@pytest.mark.parametrize("name", sorted(READS.keys() - PUBLISHED_READS))
def test_published_visibility_hides_everything_but_records(
    canaries: PostgresStoreProvider, name: str
) -> None:
    """Ensure published-only visibility hides candidates and the rest."""
    revealed = reveal(canaries, name, PUBLISHED_ONLY)

    assert revealed == []


@pytest.mark.parametrize("name", sorted(PUBLISHED_READS))
def test_published_visibility_sees_published_rows(
    canaries: PostgresStoreProvider, name: str
) -> None:
    """Ensure published-only visibility shows published record rows."""
    revealed = reveal(canaries, name, PUBLISHED_ONLY)

    assert revealed


def test_published_visibility_drops_candidate_rows(
    canaries: PostgresStoreProvider,
) -> None:
    """Ensure listings at the published level hold no candidate row."""
    with canaries.unit_of_work() as store:
        rows = store.list_records(CANARY, visibility=PUBLISHED_ONLY)
        hits = store.search(
            SearchQuery(page=1, page_size=MAX_PAGE_SIZE),
            policies={},
            visibility=PUBLISHED_ONLY,
        ).items
        facets = store.list_facets(visibility=PUBLISHED_ONLY)
        everything = store.list_facets(visibility=FULL)

    assert [row.kind for row in rows] == [RecordState.PUBLISHED]
    assert {(hit.namespace, hit.kind) for hit in hits} == {
        (SECOND, RecordState.PUBLISHED)
    }
    assert U3 not in {hit.adr_uuid for hit in hits}
    assert [entry.count for entry in facets] == [1]
    assert [entry.count for entry in everything] == [2]


def _linker(
    store: CatalogStore, adr_uuid: uuid.UUID, links: Links, draft: bool
) -> None:
    """
    Publish a canary of ``second`` with the given links.

    :param store: Store of the unit of work.
    :param adr_uuid: The canary's UUID.
    :param links: Its links.
    :param draft: Its draft flag.
    """
    write = put_record(
        store,
        source_id="remote",
        adr_uuid=adr_uuid,
        path=f"doc/Canary-{adr_uuid}.md",
        title=f"Canary {adr_uuid}",
    )
    store.upsert_published(dataclasses.replace(write, links=links, draft=draft))


def test_hidden_linkers_are_redacted(provider: PostgresStoreProvider) -> None:
    """Ensure hidden linkers keep only namespace, link and draft flag."""
    viewed = AdrId("test", U4)
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=U4, path="v.md"))
        _linker(store, U1, Links(obsoletes=(viewed,)), draft=False)
        _linker(
            store, U2, Links(updates=(viewed,), obsoletes=(CANARY,)), draft=True
        )
        _linker(store, U3, Links(corrects=viewed), draft=False)
        _linker(store, U5, Links(updates=(CANARY,)), draft=False)
        related = store.list_relationship_candidates(
            viewed, [CANARY], visibility=Visibility.internal(["test"])
        )
        control = store.list_relationship_candidates(
            viewed, [CANARY], visibility=Visibility.internal(["test", SECOND])
        )

    assert related == (
        [],
        [
            HiddenLink(InboundType.OBSOLETED_BY, SECOND, viewed, dormant=False),
            HiddenLink(InboundType.UPDATED_BY, SECOND, viewed, dormant=True),
        ],
    )
    summaries, hidden = control
    assert ([s.adr_id.uuid for s in summaries], hidden) == ([U1, U2, U3], [])


def test_redacted_linker_is_never_a_link_target(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure no authored link resolves to a redacted hidden linker."""
    viewed = AdrId("test", U4)
    reader = Visibility.internal(["test"])
    first_stand_in = AdrId(SECOND, uuid.UUID(int=1))
    with provider.unit_of_work() as store:
        write = put_record(store, adr_uuid=U4, path="v.md")
        store.upsert_published(
            dataclasses.replace(write, links=Links(updates=(first_stand_in,)))
        )
        _linker(store, U1, Links(obsoletes=(viewed,)), draft=False)
        record = store.get_published(viewed, visibility=reader)
        assert record is not None
        found = build_relationships(
            store, record, visibility=reader, namespaces=["test"]
        )

    assert [
        (link.resolved, link.restricted) for link in found.outbound_links
    ] == [(False, True)]
    assert [issue.code for issue in found.issues] == [
        IssueCode.UNKNOWN_NAMESPACE
    ]


@pytest.mark.parametrize(
    "uuids", [(U1, U2), (U2, U1)], ids=["ascending", "descending"]
)
def test_hidden_links_do_not_reveal_uuid_order(
    provider: PostgresStoreProvider, uuids: tuple[uuid.UUID, uuid.UUID]
) -> None:
    """Ensure hidden links are ordered only by what they show."""
    viewed = AdrId("test", U4)
    updater, obsoleter = uuids
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=U4, path="v.md"))
        _linker(store, updater, Links(updates=(viewed,)), draft=False)
        _linker(store, obsoleter, Links(obsoletes=(viewed,)), draft=False)
        _related, hidden = store.list_relationship_candidates(
            viewed, [], visibility=Visibility.internal(["test"])
        )

    assert [link.link_type for link in hidden] == [
        InboundType.OBSOLETED_BY,
        InboundType.UPDATED_BY,
    ]
