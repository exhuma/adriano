"""
Parity between the SQL approval state and ``domain.approval.evaluate``.

Every scenario (``tests/storage/parity_scenarios.py``) gets its own ADR
UUID; some are copied, with other decisions, into a second namespace
under the same UUIDs and digests. For each policy variant the state
computed by the store (search items and the ``needs_approval`` filter)
must equal the domain evaluation over the ADR's own stored events, and
no copy may take a decision of the other namespace. The browse path
(state joined after paging) and the filtered path (state joined before
paging) are both checked, with and without a text query and across page
boundaries. Erratum rows check that the ``record_kind`` filter combines
with both paths, and draft rows that ``draft`` comes before every other
state.
"""

import uuid

import pytest

from app.domain.approval import ApprovalStateCode, Policy, evaluate
from app.domain.values import RecordKind
from app.storage.port import (
    MAX_PAGE_SIZE,
    CatalogStore,
    RecordState,
    SearchFilters,
    SearchItem,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.parity_scenarios import (
    DRAFTS,
    ERRATA,
    EXPECTED_TOTAL,
    MIRROR_NAMESPACE,
    MIRRORED,
    MULTI_ROW,
    NAMESPACE,
    POLICIES,
    SCENARIOS,
    scenario_id,
    scenario_uuid,
    store_scenarios,
)


@pytest.fixture
def scenarios(
    provider: PostgresStoreProvider, second_namespace: str
) -> PostgresStoreProvider:
    """
    Store every scenario and the copies in the second namespace.

    :param provider: Clean provider.
    :param second_namespace: Registers the copies' registration.
    :returns: The provider.
    """
    with provider.unit_of_work() as store:
        store_scenarios(store)
    return provider


def _key(item: SearchItem) -> tuple[str, uuid.UUID, str, str]:
    """
    Build the row key of a search hit.

    :param item: The hit.
    :returns: ``(namespace, adr_uuid, kind, ref)``.
    """
    return (item.namespace, item.adr_uuid, item.kind.value, item.ref)


def _all_pages(
    store: CatalogStore,
    query: str | None,
    filters: SearchFilters,
    policy: Policy | None,
    page_size: int,
) -> list[SearchItem]:
    """
    Collect every page of a search.

    :param store: Store.
    :param query: Text query.
    :param filters: Filters.
    :param policy: Policy.
    :param page_size: Page size.
    :returns: The items of all pages, in order.
    """
    items: list[SearchItem] = []
    page = 1
    while True:
        result = store.search(query, filters, page, page_size, policy=policy)
        items += result.items
        if page * page_size >= result.total:
            assert len(items) == result.total
            return items
        page += 1


@pytest.mark.parametrize("kind", list(EXPECTED_TOTAL))
@pytest.mark.parametrize("query", [None, "divergent", "body"])
@pytest.mark.parametrize("policy_name", list(POLICIES))
def test_sql_state_matches_domain(
    scenarios: PostgresStoreProvider,
    policy_name: str,
    query: str | None,
    kind: RecordState | None,
) -> None:
    """Ensure every row's SQL state equals the domain evaluation."""
    policy = POLICIES[policy_name]
    with scenarios.unit_of_work() as store:
        page = store.search(
            query, SearchFilters(kind=kind), 1, MAX_PAGE_SIZE, policy=policy
        )
        needs = store.search(
            query,
            SearchFilters(needs_approval=True, kind=kind),
            1,
            MAX_PAGE_SIZE,
            policy=policy,
        )
        expected = {}
        for item in page.items:
            events = store.list_decisions(item.id)
            expected[_key(item)] = evaluate(
                policy,
                [event.as_view() for event in events],
                item.digest,
                approvable=True,
                draft=item.draft,
            )
    # Candidate bodies never contain the word "body".
    assert page.items or (query == "body" and kind is RecordState.CANDIDATE)
    if query is None:
        assert page.total == EXPECTED_TOTAL[kind]
    for item in page.items:
        assert item.approval_state is expected[_key(item)].state, item.title
    assert [_key(item) for item in needs.items] == [
        _key(item) for item in page.items if expected[_key(item)].needs_approval
    ]
    assert {_key(item): item.approval_state for item in needs.items} == {
        _key(item): item.approval_state
        for item in page.items
        if expected[_key(item)].needs_approval
    }
    assert needs.total == len(needs.items)


@pytest.mark.parametrize("needs_approval", [False, True])
@pytest.mark.parametrize("policy_name", list(POLICIES))
def test_small_pages_match_one_large_page(
    scenarios: PostgresStoreProvider, policy_name: str, needs_approval: bool
) -> None:
    """Ensure paging yields the same rows, order and states."""
    policy = POLICIES[policy_name]
    filters = SearchFilters(needs_approval=needs_approval)
    with scenarios.unit_of_work() as store:
        whole = store.search(None, filters, 1, MAX_PAGE_SIZE, policy=policy)
        paged = _all_pages(store, None, filters, policy, page_size=4)
    assert paged == list(whole.items)


def test_fixture_covers_every_required_state(
    scenarios: PostgresStoreProvider,
) -> None:
    """Ensure the fixture exercises the expected state per scenario."""
    with scenarios.unit_of_work() as store:
        items = [
            item
            for kind in (RecordState.PUBLISHED, RecordState.CANDIDATE)
            for item in store.search(
                None,
                SearchFilters(kind=kind),
                1,
                MAX_PAGE_SIZE,
                policy=POLICIES["required"],
            ).items
        ]
    by_location = {
        (item.source_id, item.project, item.title): item.approval_state
        for item in items
    }
    for name, (_, state) in SCENARIOS.items():
        assert by_location["central", "platform", name] == state, name
    by_ref = {(item.id, item.ref): item.approval_state for item in items}
    for name, (_, _, states) in MULTI_ROW.items():
        for ref, state in states.items():
            key = (scenario_id(name), ref)
            if key in by_ref:  # a search hit is one row per ADR
                assert by_ref[key] == state, (name, ref)
    for name, (_, _, states) in DRAFTS.items():
        for ref, state in states.items():
            assert by_ref[scenario_id(name), ref] == state, (name, ref)
    # Of competing candidates only the newest is a hit.
    assert (scenario_id("competing_candidates"), "feature-b") in by_ref


def test_decisions_stay_in_their_namespace(
    scenarios: PostgresStoreProvider,
) -> None:
    """Ensure copies under the same UUIDs keep their own decisions."""
    filters = SearchFilters(namespaces=frozenset({MIRROR_NAMESPACE}))
    with scenarios.unit_of_work() as store:
        copies = store.search(
            None, filters, 1, MAX_PAGE_SIZE, policy=POLICIES["required"]
        ).items
        original = store.list_decisions(scenario_id("none"))
    assert {item.adr_uuid for item in copies} == {
        scenario_uuid(name) for name in MIRRORED
    }
    assert {item.approval_state for item in copies} == {
        ApprovalStateCode.ACCEPTED
    }
    assert original == []


@pytest.mark.parametrize("query", [None, "divergent"])
@pytest.mark.parametrize("needs_approval", [False, True])
@pytest.mark.parametrize(
    "record_kind", [None, RecordKind.DECISION, RecordKind.ERRATUM]
)
@pytest.mark.parametrize("policy_name", list(POLICIES))
def test_record_kind_filter_matches_unfiltered_rows(
    scenarios: PostgresStoreProvider,
    policy_name: str,
    record_kind: RecordKind | None,
    needs_approval: bool,
    query: str | None,
) -> None:
    """Ensure the kind filter keeps exactly the matching rows and states."""
    policy = POLICIES[policy_name]
    unfiltered = SearchFilters(needs_approval=needs_approval)
    filtered = SearchFilters(
        needs_approval=needs_approval, record_kind=record_kind
    )
    with scenarios.unit_of_work() as store:
        whole = _all_pages(store, query, unfiltered, policy, MAX_PAGE_SIZE)
        paged = _all_pages(store, query, filtered, policy, page_size=4)
    expected = [
        item
        for item in whole
        if record_kind is None or item.record_kind is record_kind
    ]
    assert paged == expected
    if record_kind is RecordKind.ERRATUM and not needs_approval:
        assert len(paged) == len(ERRATA)


def test_fixture_covers_every_erratum_state(
    scenarios: PostgresStoreProvider,
) -> None:
    """Ensure each erratum row has its expected state and target."""
    filters = SearchFilters(record_kind=RecordKind.ERRATUM)
    with scenarios.unit_of_work() as store:
        page = store.search(
            None, filters, 1, MAX_PAGE_SIZE, policy=POLICIES["required"]
        )
    states = {item.title: item.approval_state.value for item in page.items}
    assert states == {name: state for name, (_, state) in ERRATA.items()}
    assert {item.corrects for item in page.items} == {scenario_id("none")}
    assert {item.namespace for item in page.items} == {NAMESPACE}


@pytest.mark.parametrize("needs_approval", [False, True])
@pytest.mark.parametrize("draft", [True, False])
@pytest.mark.parametrize("policy_name", list(POLICIES))
def test_draft_filter_matches_unfiltered_rows(
    scenarios: PostgresStoreProvider,
    policy_name: str,
    draft: bool,
    needs_approval: bool,
) -> None:
    """Ensure the draft filter keeps exactly the matching rows."""
    policy = POLICIES[policy_name]
    unfiltered = SearchFilters(needs_approval=needs_approval)
    filtered = SearchFilters(needs_approval=needs_approval, draft=draft)
    with scenarios.unit_of_work() as store:
        whole = _all_pages(store, None, unfiltered, policy, MAX_PAGE_SIZE)
        paged = _all_pages(store, None, filtered, policy, page_size=4)
    assert paged == [item for item in whole if item.draft is draft]
    assert paged or needs_approval
