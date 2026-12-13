"""
The API keeps namespaces apart, end to end.

The catalog of :func:`tests.routers.approval.support.catalog_yaml` gets
a second namespace ``second`` with a pollable and pushable registration
``remote``. The same UUID pushed or seeded in ``test`` and ``second`` is
two ADRs: separate detail pages, candidates, decisions, links, errata,
search hits, facets and not-indexed entries. An unknown namespace in a
path answers exactly like an unknown record.
"""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.domain.issues import IssueCode, error
from app.storage.port import IntakeKind, NotIndexedKey, NotIndexedWrite
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.approval.support import (
    OTHER_TOKEN,
    adr_text,
    as_user,
    candidate,
    catalog_yaml,
    push,
)
from tests.routers.approval.test_errata import erratum_text
from tests.routers.conftest import adr, seed

ADR = uuid.UUID("0b0c2f4e-3333-4a4a-9a9a-000000000001")
OTHER = uuid.UUID("0b0c2f4e-3333-4a4a-9a9a-000000000002")
REMOTE_TOKEN = "push-remote-" + "d4" * 16

#: The ``remote`` registration in namespace ``second``.
REMOTE = """  - id: remote
    namespace: second
    type: filesystem
    root: {root}
    published_ref: local
    intake: [poll, push]
    push_tokens_env: [ADRIANO_PUSH_TOKEN_REMOTE]
"""


@pytest.fixture
def catalog_file(
    tmp_path: Path, root: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """
    Write the test catalog with a second namespace and ``remote``.

    :param tmp_path: Pytest temporary directory.
    :param root: Filesystem root.
    :param monkeypatch: Pytest monkeypatch (exports the push token).
    :returns: The file path.
    """
    monkeypatch.setenv("ADRIANO_PUSH_TOKEN_REMOTE", REMOTE_TOKEN)
    text = catalog_yaml(root).replace(
        "    approval_policy: global\n",
        "    approval_policy: global\n"
        "  - id: second\n    title: Second\n    approval_policy: global\n",
        1,
    )
    text = text.replace(
        "\napproval_policies:",
        REMOTE.format(root=root) + "\napproval_policies:",
    )
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _detail(client: TestClient, namespace: str, adr_uuid: object) -> Any:
    """
    Read a record's detail page.

    :param client: Test client.
    :param namespace: Namespace.
    :param adr_uuid: UUID.
    :returns: The JSON body.
    """
    response = client.get(f"/api/v1/ns/{namespace}/records/{adr_uuid}")
    assert response.status_code == 200, response.text
    return response.json()


def _seed_both(provider: PostgresStoreProvider) -> None:
    """
    Publish :data:`ADR` in both namespaces with different titles.

    :param provider: Store provider.
    """
    with provider.lock_registration("central") as store:
        seed(store, content=adr(ADR, title="Here"))
    with provider.lock_registration("remote") as store:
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
def test_unknown_namespace_answers_like_an_unknown_record(
    client: TestClient,
    provider: PostgresStoreProvider,
    method: str,
    tail: str,
) -> None:
    """Ensure status, code and body match, apart from the echoed id."""
    _seed_both(provider)
    body = {"action": "accepted"} if method == "POST" else None

    unknown_ns = client.request(
        method, f"/api/v1/ns/nowhere/records/{ADR}{tail}", json=body
    )
    unknown_uuid = client.request(
        method, f"/api/v1/ns/test/records/{OTHER}{tail}", json=body
    )

    assert unknown_ns.status_code == unknown_uuid.status_code == 404
    expected = unknown_uuid.text.replace(f"test:{OTHER}", f"nowhere:{ADR}")
    assert unknown_ns.json() == json.loads(expected)
    assert unknown_ns.json()["code"] == "record_not_found"


def test_same_uuid_and_ref_push_into_each_namespace(
    client: TestClient,
) -> None:
    """Ensure no 409 across namespaces, but still one within each."""
    here = push(client, candidate(ADR))
    there = push(
        client,
        candidate(ADR, source_id="remote", content=adr_text(ADR, title="X")),
        token=REMOTE_TOKEN,
    )
    clash = push(
        client,
        candidate(ADR, source_id="other", project="payments"),
        token=OTHER_TOKEN,
    )

    assert (here.status_code, there.status_code) == (201, 201)
    assert there.json()["namespace"] == "second"
    assert there.json()["catalog_path"] == (
        f"/ns/second/records/{ADR}/candidates/feature/catalog"
    )
    assert clash.status_code == 409
    assert clash.json()["code"] == "duplicate_uuid"
    assert _detail(client, "test", ADR)["metadata"]["title"] == (
        "Use a catalog"
    )
    assert _detail(client, "second", ADR)["metadata"]["title"] == "X"


def test_decisions_stay_in_their_namespace(client: TestClient) -> None:
    """Ensure accepting one namespace's ADR leaves the other pending."""
    push(client, candidate(ADR))
    push(client, candidate(ADR, source_id="remote"), token=REMOTE_TOKEN)
    as_user(client)

    accepted = client.post(
        f"/api/v1/ns/test/records/{ADR}/decisions",
        json={"action": "accepted"},
    )

    assert accepted.status_code == 201, accepted.text
    here = _detail(client, "test", ADR)
    there = _detail(client, "second", ADR)
    assert here["metadata"]["digest"] == there["metadata"]["digest"]
    assert here["approval"]["state"] == "accepted"
    assert len(here["approval"]["history"]) == 1
    assert there["approval"]["state"] == "pending"
    assert there["approval"]["history"] == []


def test_links_and_errata_resolve_in_their_namespace(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure a link or erratum never reaches the same UUID elsewhere."""
    with provider.lock_registration("central") as store:
        seed(store, content=adr(ADR, title="Here"))
    with provider.lock_registration("remote") as store:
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

    here = _detail(client, "test", ADR)
    linking = _detail(client, "second", OTHER)

    assert (here["inbound_links"], here["errata"]) == ([], [])
    assert here["status"] != "obsoleted"
    [outbound] = linking["outbound_links"]
    assert (outbound["target_namespace"], outbound["resolved"]) == (
        "second",
        False,
    )


def _search(client: TestClient, **params: Any) -> list[tuple[str, str]]:
    """
    Search and return ``(namespace, title)`` of every hit.

    :param client: Test client.
    :param params: Query parameters.
    :returns: The hits.
    """
    response = client.get("/api/v1/records", params=params)
    assert response.status_code == 200, response.text
    return sorted(
        (i["namespace"], i["title"]) for i in response.json()["items"]
    )


def test_search_lists_both_and_filters_by_namespace(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure each namespace is a hit and ``namespace`` repeats."""
    _seed_both(provider)

    assert _search(client) == [("second", "There"), ("test", "Here")]
    assert _search(client, namespace="second") == [("second", "There")]
    assert _search(client, namespace=["test", "second"]) == [
        ("second", "There"),
        ("test", "Here"),
    ]
    assert _search(client, namespace="nowhere") == []


def test_facets_group_per_namespace(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure namespace facets carry the configured title and count."""
    _seed_both(provider)
    with provider.lock_registration("central") as store:
        seed(store, path="doc/decisions/b.md", content=adr(OTHER))

    facets = client.get("/api/v1/facets").json()

    assert facets["namespaces"] == [
        {"id": "second", "title": "Second", "count": 1},
        {"id": "test", "title": "Test", "count": 2},
    ]
    assert [(s["namespace"], s["source_id"]) for s in facets["sources"]] == [
        ("second", "remote"),
        ("test", "central"),
    ]


def test_not_indexed_filters_by_namespace(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure entries carry their namespace and the filter selects it."""
    for source_id, namespace in (("central", "test"), ("remote", "second")):
        with provider.lock_registration(source_id) as store:
            store.put_not_indexed(
                NotIndexedWrite(
                    key=NotIndexedKey(source_id, "platform", "x.md", "local"),
                    namespace=namespace,
                    origin=IntakeKind.POLL,
                    reasons=(error(IssueCode.BAD_UUID, "bad"),),
                )
            )

    def listed(**params: Any) -> list[tuple[str, str]]:
        body = client.get("/api/v1/not-indexed", params=params).json()
        return [(i["namespace"], i["source_id"]) for i in body["items"]]

    assert sorted(listed()) == [("second", "remote"), ("test", "central")]
    assert listed(namespace="second") == [("second", "remote")]
    assert listed(namespace="nowhere") == []
