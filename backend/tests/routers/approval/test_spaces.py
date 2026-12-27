"""
The API keeps spaces apart, end to end.

Beside ``test`` there is a space ``second`` with the source ``remote``.
The same UUID pushed or seeded in ``test`` and ``second`` is
two ADRs: separate detail pages, candidates, decisions, links, errata,
search hits, facets and not-indexed entries. An unknown space in a
path answers exactly like an unknown record.
"""

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.domain.issues import IssueCode, error
from app.storage.port import IntakeKind, NotIndexedKey, NotIndexedWrite
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.approval.support import (
    OTHER_TOKEN,
    SECOND_SPACE,
    TEST_SPACE,
    adr_text,
    as_user,
    candidate,
    push,
    token_of,
)
from tests.routers.approval.test_errata import erratum_text
from tests.routers.conftest import adr, get_detail, record_path, seed
from tests.support.catalog import SpaceSpec
from tests.support.catalog import source_id as id_of

ADR = uuid.UUID("0b0c2f4e-3333-4a4a-9a9a-000000000001")
OTHER = uuid.UUID("0b0c2f4e-3333-4a4a-9a9a-000000000002")
REMOTE_TOKEN = token_of("remote")


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name the spaces ``test`` and ``second``.

    :returns: The spaces.
    """
    return (TEST_SPACE, SECOND_SPACE)


def _seed_both(provider: PostgresStoreProvider) -> None:
    """
    Publish :data:`ADR` in both spaces with different titles.

    :param provider: Store provider.
    """
    with provider.unit_of_work() as store:
        seed(store, content=adr(ADR, title="Here"))
    with provider.unit_of_work() as store:
        seed(store, source_id="remote", content=adr(ADR, title="There"))


@pytest.mark.parametrize(
    ("method", "tail"),
    [
        ("GET", ""),
        ("GET", "/candidates/feature/x"),
        ("GET", "/diff"),
        ("POST", "/decisions"),
    ],
)
def test_unknown_space_answers_like_an_unknown_record(
    client: TestClient,
    provider: PostgresStoreProvider,
    method: str,
    tail: str,
) -> None:
    """Ensure status, code and body match, apart from the echoed id."""
    _seed_both(provider)
    body = {"action": "accepted"} if method == "POST" else None

    unknown_ns = client.request(
        method, record_path(ADR, space="nowhere") + tail, json=body
    )
    unknown_uuid = client.request(method, record_path(OTHER) + tail, json=body)

    assert unknown_ns.status_code == unknown_uuid.status_code == 404
    expected = unknown_uuid.text.replace(f"test:{OTHER}", f"nowhere:{ADR}")
    assert unknown_ns.json() == json.loads(expected)
    assert unknown_ns.json()["code"] == "record_not_found"


def test_same_uuid_and_ref_push_into_each_space(
    client: TestClient,
) -> None:
    """Ensure no 409 across spaces, but still one within each."""
    here = push(client, candidate(ADR))
    there = push(
        client,
        candidate(ADR, content=adr_text(ADR, title="X")),
        token=REMOTE_TOKEN,
    )
    clash = push(
        client,
        candidate(ADR, project="payments"),
        token=OTHER_TOKEN,
    )

    assert (here.status_code, there.status_code) == (201, 201)
    assert there.json()["space"] == "second"
    assert there.json()["catalog_path"] == (
        f"/spaces/second/records/{ADR}/candidates/feature/catalog"
    )
    assert clash.status_code == 409
    assert clash.json()["code"] == "duplicate_uuid"
    assert get_detail(client, ADR, space="test")["metadata"]["title"] == (
        "Use a catalog"
    )
    assert get_detail(client, ADR, space="second")["metadata"]["title"] == "X"


def test_decisions_stay_in_their_space(client: TestClient) -> None:
    """Ensure accepting one space's ADR leaves the other pending."""
    push(client, candidate(ADR))
    push(client, candidate(ADR), token=REMOTE_TOKEN)
    as_user(client)

    accepted = client.post(
        f"{record_path(ADR)}/decisions",
        json={"action": "accepted"},
    )

    assert accepted.status_code == 201, accepted.text
    here = get_detail(client, ADR, space="test")
    there = get_detail(client, ADR, space="second")
    assert here["metadata"]["digest"] == there["metadata"]["digest"]
    assert here["approval"]["state"] == "accepted"
    assert len(here["approval"]["history"]) == 1
    assert there["approval"]["state"] == "pending"
    assert there["approval"]["history"] == []


def test_links_and_errata_resolve_in_their_space(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure a link or erratum never reaches the same UUID elsewhere."""
    with provider.unit_of_work() as store:
        seed(store, content=adr(ADR, title="Here"))
    with provider.unit_of_work() as store:
        seed(
            store,
            source_id="remote",
            content=adr(OTHER, extra=f"obsoletes: [{ADR}]\n"),
        )
        seed(
            store,
            source_id="remote",
            path="doc/decisions/errata/2024-04-01-x.md",
            content=erratum_text(uuid.uuid4(), ADR).encode(),
        )

    here = get_detail(client, ADR, space="test")
    linking = get_detail(client, OTHER, space="second")

    assert (here["inbound_links"], here["errata"]) == ([], [])
    assert here["status"] != "obsoleted"
    [outbound] = linking["outbound_links"]
    assert (outbound["target_space"], outbound["resolved"]) == (
        "second",
        False,
    )


def _search(client: TestClient, **params: Any) -> list[tuple[str, str]]:
    """
    Search and return ``(space, title)`` of every hit.

    :param client: Test client.
    :param params: Query parameters.
    :returns: The hits.
    """
    response = client.get("/api/v1/records", params=params)
    assert response.status_code == 200, response.text
    return sorted((i["space"], i["title"]) for i in response.json()["items"])


def test_search_lists_both_and_filters_by_space(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure each space is a hit and ``space`` repeats."""
    _seed_both(provider)

    assert _search(client) == [("second", "There"), ("test", "Here")]
    assert _search(client, space="second") == [("second", "There")]
    assert _search(client, space=["test", "second"]) == [
        ("second", "There"),
        ("test", "Here"),
    ]
    assert _search(client, space="nowhere") == []


def test_facets_group_per_space(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure space facets carry the name and count."""
    _seed_both(provider)
    with provider.unit_of_work() as store:
        seed(store, path="doc/decisions/b.md", content=adr(OTHER))

    facets = client.get("/api/v1/facets").json()

    assert facets["spaces"] == [
        {"slug": "second", "name": "Second", "count": 1},
        {"slug": "test", "name": "Test", "count": 2},
    ]
    assert [(s["space"], s["source"]) for s in facets["sources"]] == [
        ("second", "remote"),
        ("test", "central"),
    ]


def test_not_indexed_filters_by_space(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure entries carry their space and the filter selects it."""
    for source_id, space in (("central", "test"), ("remote", "second")):
        with provider.unit_of_work() as store:
            store.put_not_indexed(
                NotIndexedWrite(
                    key=NotIndexedKey(
                        id_of(source_id), "platform", "x.md", "local"
                    ),
                    space=space,
                    origin=IntakeKind.SYNC,
                    reasons=(error(IssueCode.BAD_UUID, "bad"),),
                )
            )

    def listed(**params: Any) -> list[tuple[str, str]]:
        body = client.get("/api/v1/not-indexed", params=params).json()
        return [(i["space"], i["source"]) for i in body["items"]]

    assert sorted(listed()) == [("second", "remote"), ("test", "central")]
    assert listed(space="second") == [("second", "remote")]
    assert listed(space="nowhere") == []
