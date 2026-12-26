"""
Parity between the SQL approval state and ``domain.approval.evaluate``.

Every scenario (``tests/storage/parity_scenarios.py``) gets its own ADR
UUID; some are copied, with other decisions, into a second namespace
under the same UUIDs and digests. Each policy mapping puts the two
namespaces under a policy each: the same or different, required, not
required, missing or absent from the mapping. For each mapping the
state computed by the store (search items and the ``needs_approval``
filter) must equal the domain evaluation of every row under the policy
of its own namespace, over its ADR's own stored events, and no copy may
take a decision of the other namespace. The browse path (state joined
after paging) and the filtered path (state joined before paging) are
both checked, with and without a text query and across page
boundaries. Erratum rows check that the ``record_kind`` filter combines
with both paths, and draft rows that ``draft`` comes before every other
state.

The tests only read, so the scenarios are stored once for the module.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping

import pytest
from sqlalchemy import Engine

from app.domain.approval import ApprovalStateCode, Policy, evaluate
from app.domain.values import RecordKind
from app.storage.port import (
    MAX_PAGE_SIZE,
    CatalogStore,
    RecordState,
    SearchFilters,
    SearchItem,
    SearchQuery,
)
from app.storage.postgres.approval_sql import approval_join
from app.storage.postgres.records import RECORD
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import (
    EVERYTHING,
    SOURCES,
    sync_test_registrations,
    truncate_all,
)
from tests.storage.parity_scenarios import (
    DRAFTS,
    ERRATA,
    EXPECTED_TOTAL,
    MIRROR_NAMESPACE,
    MIRROR_SOURCE,
    MIRRORED,
    MULTI_ROW,
    NAMESPACE,
    POLICIES,
    REQUIRED,
    SCENARIOS,
    scenario_id,
    scenario_uuid,
    store_scenarios,
)

type Policies = Mapping[str, Policy | None]


@pytest.fixture(scope="module")
def scenarios(migrated_engine: Engine) -> PostgresStoreProvider:
    """
    Store every scenario and the copies in the second namespace, once.

    :param migrated_engine: Session-wide migrated engine; its tables are
        emptied first, like the ``engine`` fixture does per test.
    :returns: A provider over the stored scenarios.
    """
    with migrated_engine.begin() as connection:
        truncate_all(connection)
    sync_test_registrations(migrated_engine, (*SOURCES, MIRROR_SOURCE))
    provider = PostgresStoreProvider(migrated_engine)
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
    policies: Policies,
    page_size: int,
) -> list[SearchItem]:
    """
    Collect every page of a search.

    :param store: Store.
    :param query: Text query.
    :param filters: Filters.
    :param policies: Policy per namespace.
    :param page_size: Page size.
    :returns: The items of all pages, in order.
    """
    items: list[SearchItem] = []
    page = 1
    while True:
        result = store.search(
            SearchQuery(
                text=query, filters=filters, page=page, page_size=page_size
            ),
            policies=policies,
            visibility=EVERYTHING,
        )
        items += result.items
        if page * page_size >= result.total:
            assert len(items) == result.total
            return items
        page += 1


#: Filter composition depends on the policy only through "needs approval
#: or not", so the filter tests run under the two uniform mappings that
#: differ there; the full policy axis stays in the core parity tests.
FILTER_POLICIES = ["required/required", "not_required/not_required"]


@pytest.mark.parametrize("kind", list(EXPECTED_TOTAL))
@pytest.mark.parametrize("query", [None, "divergent", "body"])
@pytest.mark.parametrize("policy_name", list(POLICIES))
def test_sql_state_matches_domain(
    scenarios: PostgresStoreProvider,
    policy_name: str,
    query: str | None,
    kind: RecordState | None,
) -> None:
    """Ensure each row's SQL state equals its namespace's domain state."""
    policies = POLICIES[policy_name]
    with scenarios.unit_of_work() as store:
        page = store.search(
            SearchQuery(
                text=query,
                filters=SearchFilters(kind=kind),
                page=1,
                page_size=MAX_PAGE_SIZE,
            ),
            policies=policies,
            visibility=EVERYTHING,
        )
        needs = store.search(
            SearchQuery(
                text=query,
                filters=SearchFilters(needs_approval=True, kind=kind),
                page=1,
                page_size=MAX_PAGE_SIZE,
            ),
            policies=policies,
            visibility=EVERYTHING,
        )
        expected = {}
        for item in page.items:
            events = store.list_decisions(item.id, visibility=EVERYTHING)
            expected[_key(item)] = evaluate(
                policies.get(item.namespace),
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
    policies = POLICIES[policy_name]
    filters = SearchFilters(needs_approval=needs_approval)
    with scenarios.unit_of_work() as store:
        whole = store.search(
            SearchQuery(
                text=None, filters=filters, page=1, page_size=MAX_PAGE_SIZE
            ),
            policies=policies,
            visibility=EVERYTHING,
        )
        paged = _all_pages(store, None, filters, policies, page_size=4)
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
                SearchQuery(
                    text=None,
                    filters=SearchFilters(kind=kind),
                    page=1,
                    page_size=MAX_PAGE_SIZE,
                ),
                policies=REQUIRED,
                visibility=EVERYTHING,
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
            SearchQuery(
                text=None, filters=filters, page=1, page_size=MAX_PAGE_SIZE
            ),
            policies=REQUIRED,
            visibility=EVERYTHING,
        ).items
        original = store.list_decisions(
            scenario_id("none"), visibility=EVERYTHING
        )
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
@pytest.mark.parametrize("policy_name", FILTER_POLICIES)
def test_record_kind_filter_matches_unfiltered_rows(
    scenarios: PostgresStoreProvider,
    policy_name: str,
    record_kind: RecordKind | None,
    needs_approval: bool,
    query: str | None,
) -> None:
    """Ensure the kind filter keeps exactly the matching rows and states."""
    policies = POLICIES[policy_name]
    unfiltered = SearchFilters(needs_approval=needs_approval)
    filtered = SearchFilters(
        needs_approval=needs_approval, record_kind=record_kind
    )
    with scenarios.unit_of_work() as store:
        whole = _all_pages(store, query, unfiltered, policies, MAX_PAGE_SIZE)
        paged = _all_pages(store, query, filtered, policies, page_size=4)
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
            SearchQuery(
                text=None, filters=filters, page=1, page_size=MAX_PAGE_SIZE
            ),
            policies=REQUIRED,
            visibility=EVERYTHING,
        )
    states = {item.title: item.approval_state.value for item in page.items}
    assert states == {name: state for name, (_, state) in ERRATA.items()}
    assert {item.corrects for item in page.items} == {scenario_id("none")}
    assert {item.namespace for item in page.items} == {NAMESPACE}


@pytest.mark.parametrize("needs_approval", [False, True])
@pytest.mark.parametrize("draft", [True, False])
@pytest.mark.parametrize("policy_name", FILTER_POLICIES)
def test_draft_filter_matches_unfiltered_rows(
    scenarios: PostgresStoreProvider,
    policy_name: str,
    draft: bool,
    needs_approval: bool,
) -> None:
    """Ensure the draft filter keeps exactly the matching rows."""
    policies = POLICIES[policy_name]
    unfiltered = SearchFilters(needs_approval=needs_approval)
    filtered = SearchFilters(needs_approval=needs_approval, draft=draft)
    with scenarios.unit_of_work() as store:
        whole = _all_pages(store, None, unfiltered, policies, MAX_PAGE_SIZE)
        paged = _all_pages(store, None, filtered, policies, page_size=4)
    assert paged == [item for item in whole if item.draft is draft]
    assert paged or needs_approval


def _states_by_namespace(
    items: list[SearchItem],
) -> dict[str, set[ApprovalStateCode]]:
    """
    Collect the approval states of the non-draft hits per namespace.

    :param items: Search hits.
    :returns: Namespace to the set of states.
    """
    states: dict[str, set[ApprovalStateCode]] = defaultdict(set)
    for item in items:
        if not item.draft:
            states[item.namespace].add(item.approval_state)
    return states


@pytest.mark.parametrize("policy_name", list(POLICIES))
def test_each_namespace_follows_its_own_policy(
    scenarios: PostgresStoreProvider, policy_name: str
) -> None:
    """Ensure missing and not-required policies apply per namespace."""
    policies = POLICIES[policy_name]
    with scenarios.unit_of_work() as store:
        items = store.search(
            SearchQuery(
                text=None,
                filters=SearchFilters(),
                page=1,
                page_size=MAX_PAGE_SIZE,
            ),
            policies=policies,
            visibility=EVERYTHING,
        ).items

    states = _states_by_namespace(list(items))

    for namespace in (NAMESPACE, MIRROR_NAMESPACE):
        policy = policies.get(namespace)
        if policy is None:
            assert states[namespace] == {ApprovalStateCode.POLICY_MISSING}
        elif not policy.required:
            assert states[namespace] == {ApprovalStateCode.NOT_REQUIRED}
        else:
            assert states[namespace].isdisjoint(
                {
                    ApprovalStateCode.POLICY_MISSING,
                    ApprovalStateCode.NOT_REQUIRED,
                }
            )


@pytest.mark.parametrize(
    ("policy_name", "joined"),
    [(name, "required" in name.split("/")) for name in POLICIES],
)
def test_decisions_are_joined_only_when_a_namespace_requires_approval(
    policy_name: str, joined: bool
) -> None:
    """Ensure the state comes from the row alone without required policy."""
    source, _state = approval_join(RECORD, POLICIES[policy_name])

    assert (source is not RECORD) is joined
