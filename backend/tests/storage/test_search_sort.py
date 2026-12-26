"""Integration tests for the search sort orders (``SearchSort``)."""

import dataclasses
import datetime
import uuid

import pytest
from sqlalchemy import Engine, text

from app.domain.approval import Policy
from app.domain.values import RecordKind
from app.storage.port import (
    MAX_PAGE_SIZE,
    RecordWrite,
    SearchFilters,
    SearchQuery,
    SearchSort,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING, accepted_decision, put_record

#: Every scenario lives in namespace ``test``.
POLICIES = {"test": Policy(id="global", version=1)}
ALL = SearchFilters()
NEEDS_APPROVAL = SearchFilters(needs_approval=True)
#: A fixed past instant; pinned ``updated_at`` values count up from it,
#: so every later real ``now()`` is newer than all of them.
EPOCH = datetime.datetime(2020, 1, 1, tzinfo=datetime.UTC)


def titles(
    provider: PostgresStoreProvider,
    query: str | None,
    sort: SearchSort,
    filters: SearchFilters = ALL,
) -> list[str]:
    """
    Search one full page and return the hit titles in order.

    :param provider: Provider.
    :param query: Text query.
    :param sort: Requested order.
    :param filters: Filters.
    :returns: The titles.
    """
    with provider.unit_of_work() as store:
        page = store.search(
            SearchQuery(
                text=query,
                filters=filters,
                page=1,
                page_size=MAX_PAGE_SIZE,
                sort=sort,
            ),
            policies=POLICIES,
            visibility=EVERYTHING,
        )
    return [item.title for item in page.items]


def store_one(
    provider: PostgresStoreProvider,
    *,
    path: str,
    title: str,
    body: str = "Some body text.",
    adr_uuid: uuid.UUID | None = None,
) -> RecordWrite:
    """
    Store one published record in its own unit of work.

    The store sets ``updated_at`` to the transaction's ``now()``; tests
    that depend on the order pin it with :func:`pin_updated_at` instead
    of relying on distinct ``now()`` values per transaction.

    :param provider: Provider.
    :param path: File path.
    :param title: Title.
    :param body: Body text.
    :param adr_uuid: Authored UUID; default: derived from the path, so
        storing a path again updates the same ADR.
    :returns: The stored write.
    """
    adr_uuid = adr_uuid or uuid.uuid5(uuid.NAMESPACE_URL, path)
    with provider.unit_of_work() as store:
        write = put_record(
            store, path=path, title=title, body=body, adr_uuid=adr_uuid
        )
        store.upsert_published(write)
    return write


def pin_updated_at(engine: Engine, *paths: str) -> None:
    """
    Set ``updated_at`` explicitly, oldest first, in the order given.

    The record at ``paths[n]`` gets :data:`EPOCH` plus *n* minutes.

    :param engine: Test database engine.
    :param paths: Record paths, oldest first.
    """
    with engine.begin() as connection:
        for offset, path in enumerate(paths):
            connection.execute(
                text("UPDATE record SET updated_at = :at WHERE path = :path"),
                {
                    "at": EPOCH + datetime.timedelta(minutes=offset),
                    "path": path,
                },
            )


@pytest.fixture
def timeline(
    provider: PostgresStoreProvider, engine: Engine
) -> PostgresStoreProvider:
    """
    Store Alpha, Bravo, Charlie in turn, then touch Alpha and edit Bravo.

    Their ``updated_at`` is pinned to Alpha < Bravo < Charlie (all in
    the past). Alpha is then re-stored unchanged (only
    ``last_seen_at`` moves, so it keeps its pinned value) and Bravo's
    body changes (``updated_at`` moves to the real ``now()``), so the
    "recent" order is Bravo, Charlie, Alpha.

    :param provider: Clean provider.
    :param engine: Test database engine.
    :returns: The provider.
    """
    store_one(provider, path="a.md", title="Alpha", body="First.")
    store_one(provider, path="b.md", title="Bravo", body="First.")
    store_one(provider, path="c.md", title="Charlie", body="First.")
    pin_updated_at(engine, "a.md", "b.md", "c.md")
    store_one(provider, path="a.md", title="Alpha", body="First.")
    store_one(provider, path="b.md", title="Bravo", body="Edited.")
    return provider


def test_recent_follows_content_changes_only(
    timeline: PostgresStoreProvider,
) -> None:
    """Ensure ``recent`` orders by content change, not by last poll."""
    assert titles(timeline, None, SearchSort.RECENT) == [
        "Bravo",
        "Charlie",
        "Alpha",
    ]


def test_title_and_relevance_without_query(
    timeline: PostgresStoreProvider,
) -> None:
    """Ensure ``title`` is A-Z and ``relevance`` without a query too."""
    expected = ["Alpha", "Bravo", "Charlie"]
    assert titles(timeline, None, SearchSort.TITLE) == expected
    assert titles(timeline, "  ", SearchSort.RELEVANCE) == expected


@pytest.fixture
def ranked(
    provider: PostgresStoreProvider, engine: Engine
) -> PostgresStoreProvider:
    """
    Store body hits Alpha and Mike around the title hit Zulu.

    ``updated_at`` is pinned oldest to newest: Alpha, Zulu Caching,
    Mike, Nothing.

    :param provider: Clean provider.
    :param engine: Test database engine.
    :returns: The provider.
    """
    store_one(provider, path="a.md", title="Alpha", body="caching")
    store_one(provider, path="z.md", title="Zulu Caching", body="other")
    store_one(provider, path="m.md", title="Mike", body="caching")
    store_one(provider, path="n.md", title="Nothing", body="unrelated")
    pin_updated_at(engine, "a.md", "z.md", "m.md", "n.md")
    return provider


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        (SearchSort.RELEVANCE, ["Zulu Caching", "Alpha", "Mike"]),
        (SearchSort.TITLE, ["Alpha", "Mike", "Zulu Caching"]),
        (SearchSort.RECENT, ["Mike", "Zulu Caching", "Alpha"]),
    ],
)
@pytest.mark.parametrize("filters", [ALL, NEEDS_APPROVAL])
def test_each_sort_with_a_query(
    ranked: PostgresStoreProvider,
    sort: SearchSort,
    expected: list[str],
    filters: SearchFilters,
) -> None:
    """Ensure each sort orders the text hits, with or without approval."""
    assert titles(ranked, "caching", sort, filters) == expected


def test_default_sort_is_relevance(ranked: PostgresStoreProvider) -> None:
    """Ensure the store defaults to relevance (title without a query)."""
    with ranked.unit_of_work() as store:
        hit = store.search(
            SearchQuery(text="caching", filters=ALL, page=1, page_size=10),
            policies=POLICIES,
            visibility=EVERYTHING,
        )
        browse = store.search(
            SearchQuery(text=None, filters=ALL, page=1, page_size=10),
            policies=POLICIES,
            visibility=EVERYTHING,
        )
    assert [item.title for item in hit.items] == [
        "Zulu Caching",
        "Alpha",
        "Mike",
    ]
    assert [item.title for item in browse.items] == [
        "Alpha",
        "Mike",
        "Nothing",
        "Zulu Caching",
    ]


@pytest.fixture
def same_instant(provider: PostgresStoreProvider) -> PostgresStoreProvider:
    """
    Store eight records in one transaction (one ``updated_at``).

    Two pairs share a title up to case, so only the row key separates
    them.

    :param provider: Clean provider.
    :returns: The provider.
    """
    names = ["delta", "Bravo", "alpha", "Alpha", "echo", "Charlie", "bravo"]
    with provider.unit_of_work() as store:
        for index, name in enumerate([*names, "Foxtrot"]):
            store.upsert_published(
                put_record(store, path=f"{index}.md", title=name)
            )
    return provider


def page_ids(
    provider: PostgresStoreProvider,
    sort: SearchSort,
    filters: SearchFilters,
    page_size: int,
) -> list[tuple[uuid.UUID, str, str]]:
    """
    Walk every page and collect the hit row keys in order.

    :param provider: Provider.
    :param sort: Requested order.
    :param filters: Filters.
    :param page_size: Page size.
    :returns: The ``(adr_uuid, kind, ref)`` of all pages, concatenated.
    """
    result: list[tuple[uuid.UUID, str, str]] = []
    with provider.unit_of_work() as store:
        number = 1
        while True:
            page = store.search(
                SearchQuery(
                    text=None,
                    filters=filters,
                    page=number,
                    page_size=page_size,
                    sort=sort,
                ),
                policies=POLICIES,
                visibility=EVERYTHING,
            )
            result += [
                (item.adr_uuid, item.kind.value, item.ref)
                for item in page.items
            ]
            if number * page_size >= page.total:
                return result
            number += 1


@pytest.mark.parametrize("filters", [ALL, NEEDS_APPROVAL])
def test_recent_pages_are_stable_on_equal_timestamps(
    same_instant: PostgresStoreProvider,
    engine: Engine,
    filters: SearchFilters,
) -> None:
    """Ensure equal ``updated_at`` values page by title, then row key."""
    with engine.connect() as connection:
        instants = connection.execute(
            text("SELECT count(DISTINCT updated_at) FROM record")
        ).scalar_one()
        expected = [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT adr_uuid, kind, ref FROM record "
                    "ORDER BY lower(title), adr_uuid, kind, ref"
                )
            )
        ]
    assert instants == 1

    paged = page_ids(same_instant, SearchSort.RECENT, filters, 3)

    assert paged == expected
    assert paged == page_ids(same_instant, SearchSort.RECENT, filters, 50)
    assert paged == page_ids(same_instant, SearchSort.TITLE, filters, 3)


def accept(provider: PostgresStoreProvider, write: RecordWrite) -> None:
    """
    Accept the current digest of a stored record.

    :param provider: Provider.
    :param write: The stored write.
    """
    with provider.unit_of_work() as store:
        store.append_decision(accepted_decision(write))


def test_recent_with_needs_approval_and_record_kind(
    provider: PostgresStoreProvider, engine: Engine
) -> None:
    """Ensure ``recent`` keeps its order under every other filter."""
    accepted = store_one(
        provider, path="a.md", title="Accepted", adr_uuid=uuid.uuid4()
    )
    store_one(provider, path="o.md", title="Older", body="One.")
    with provider.unit_of_work() as store:
        erratum = put_record(store, path="e.md", title="Erratum")
        store.upsert_published(
            dataclasses.replace(erratum, record_kind=RecordKind.ERRATUM)
        )
    store_one(provider, path="n.md", title="Newer", body="Two.")
    pin_updated_at(engine, "a.md", "o.md", "e.md", "n.md")
    accept(provider, accepted)
    decisions = SearchFilters(record_kind=RecordKind.DECISION)
    pending_decisions = SearchFilters(
        record_kind=RecordKind.DECISION, needs_approval=True
    )
    errata = SearchFilters(record_kind=RecordKind.ERRATUM, needs_approval=True)

    recent = SearchSort.RECENT
    assert titles(provider, None, recent, decisions) == [
        "Newer",
        "Older",
        "Accepted",
    ]
    assert titles(provider, None, recent, pending_decisions) == [
        "Newer",
        "Older",
    ]
    assert titles(provider, None, recent, errata) == ["Erratum"]
    assert titles(provider, None, recent, NEEDS_APPROVAL) == [
        "Newer",
        "Erratum",
        "Older",
    ]
