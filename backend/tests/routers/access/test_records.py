"""
What the reader of A sees of B's records, decisions and entries.

Every GET route under ``/api/v1`` is scanned as the reader of A
(:func:`test_every_get_route_is_scanned` keeps the list complete): no
answer may contain a canary of B, and B's record, candidate, diff,
decision target and Not indexed entry answer exactly like unknown ones.
The links between A and B reach the reader of A only as placeholders,
whose exact content is checked here.
Data and roles: :mod:`tests.routers.access.support`.
"""

import pytest
from fastapi.testclient import TestClient

from app.storage.port import NotIndexedKey
from tests.routers.access.support import (
    A_ENTRY,
    A_PUB,
    A_SOURCES,
    B_DORMANT,
    B_DRAFT,
    B_ENTRY,
    B_PUB,
    B_TARGET,
    B_UPDATER,
    CANARY,
    UNKNOWN,
    A,
    B,
    entry_path,
    leaks,
    sources,
    swapped,
)
from tests.routers.approval.support import as_user
from tests.routers.conftest import get_detail, record_path

#: GET routes answered for the reader of A, with what B must not leak.
VISIBLE_GETS = (
    "/api/v1/records",
    f"/api/v1/records?namespace={B}",
    f"/api/v1/records?q={B_PUB}",
    f"/api/v1/records?q={CANARY}",
    "/api/v1/facets",
    "/api/v1/sources",
    "/api/v1/not-indexed",
    f"/api/v1/not-indexed?namespace={B}",
    "/api/v1/not-indexed?source_id=remote",
    "/api/v1/me",
    record_path(A_PUB),
    f"{record_path(A_PUB)}/diff",
)

#: GET routes on B's rows, each with its unknown counterpart in A.
HIDDEN_GETS = (
    (record_path(B_PUB, namespace=B), record_path(UNKNOWN)),
    (record_path(B_DRAFT, namespace=B), record_path(UNKNOWN)),
    (
        record_path(B_PUB, "feature", namespace=B),
        record_path(UNKNOWN, "feature"),
    ),
    (
        f"{record_path(B_PUB, namespace=B)}/diff",
        f"{record_path(UNKNOWN)}/diff",
    ),
)

#: Every GET route template under ``/api/v1`` the two lists cover.
SCANNED_ROUTES = frozenset(
    {
        "/api/v1/records",
        "/api/v1/facets",
        "/api/v1/sources",
        "/api/v1/not-indexed",
        "/api/v1/not-indexed/entry",
        "/api/v1/me",
        "/api/v1/ns/{namespace}/records/{adr_uuid}",
        "/api/v1/ns/{namespace}/records/{adr_uuid}/candidates/{ref}",
        "/api/v1/ns/{namespace}/records/{adr_uuid}/diff",
    }
)


def test_every_get_route_is_scanned(client: TestClient) -> None:
    """Ensure a new GET route under /api/v1 is added to this module."""
    paths = client.get("/openapi.json").json()["paths"]

    routes = {
        path
        for path, methods in paths.items()
        if path.startswith("/api/v1/") and "get" in methods
    }

    assert routes == SCANNED_ROUTES


@pytest.mark.parametrize("path", VISIBLE_GETS)
def test_reader_of_a_sees_nothing_of_b(seeded: TestClient, path: str) -> None:
    """Ensure no GET answer to the reader of A contains a canary of B."""
    response = seeded.get(path)

    assert response.status_code == 200, response.text
    assert leaks(response) == []


def _hidden_linker(link_type: str) -> dict[str, object]:
    """
    Build the placeholder of an inbound link from B.

    :param link_type: ``updated_by`` or ``obsoleted_by``.
    :returns: The expected JSON object.
    """
    return {
        "link_type": link_type,
        "source_namespace": B,
        "source_uuid": None,
        "source_title": None,
        "draft": False,
        "restricted": True,
    }


def test_links_with_b_are_placeholders(seeded: TestClient) -> None:
    """Ensure A's page names only B for links, and B's obsoletes counts."""
    detail = get_detail(seeded, A_PUB)

    assert detail["outbound_links"] == [
        {
            "link_type": "updates",
            "target_namespace": B,
            "target_uuid": str(B_TARGET),
            "resolved": False,
            "target_title": None,
            "restricted": True,
        }
    ]
    assert detail["inbound_links"] == [
        _hidden_linker("obsoleted_by"),
        _hidden_linker("updated_by"),
    ]
    assert detail["status"] == "obsoleted"
    assert detail["issues"] == []


def test_admin_sees_the_links_with_b(seeded: TestClient) -> None:
    """Ensure the placeholders stand for real links (control)."""
    as_user(seeded, sub="admin", roles=("admin",))

    detail = get_detail(seeded, A_PUB)

    [outbound] = detail["outbound_links"]
    assert (outbound["target_title"], outbound["restricted"]) == (
        f"{CANARY} target",
        False,
    )
    assert [
        (link["source_uuid"], link["draft"], link["restricted"])
        for link in detail["inbound_links"]
    ] == [
        (str(B_PUB), False, False),
        (str(B_UPDATER), False, False),
        (str(B_DORMANT), True, False),
    ]


@pytest.mark.parametrize(("hidden", "unknown"), HIDDEN_GETS)
def test_hidden_record_is_an_unknown_record(
    seeded: TestClient, hidden: str, unknown: str
) -> None:
    """Ensure B's rows answer the reader of A like unknown rows of A."""
    hidden_response = seeded.get(hidden)
    unknown_response = seeded.get(unknown)

    assert hidden_response.status_code == 404
    adr_uuid = hidden.split("/")[6]
    assert hidden_response.text == swapped(
        unknown_response, UNKNOWN, f"{B}:{adr_uuid}"
    )


def test_hidden_decision_target_is_an_unknown_record(
    seeded: TestClient,
) -> None:
    """Ensure deciding on B's record answers like an unknown record."""
    body = {"action": "accepted"}

    hidden = seeded.post(
        f"{record_path(B_PUB, namespace=B)}/decisions", json=body
    )
    unknown = seeded.post(f"{record_path(UNKNOWN)}/decisions", json=body)

    assert hidden.status_code == 404
    assert hidden.text == swapped(unknown, UNKNOWN, f"{B}:{B_PUB}")


def test_reader_without_eligibility_cannot_decide(seeded: TestClient) -> None:
    """Ensure read without reviewer eligibility is still a 403."""
    response = seeded.post(
        f"{record_path(A_PUB)}/decisions", json={"action": "accepted"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "not_eligible"


def test_hidden_not_indexed_entry_is_an_unknown_entry(
    seeded: TestClient,
) -> None:
    """Ensure B's Not indexed entry answers like an unknown location."""
    unknown_key = NotIndexedKey("central", "platform", "doc/none.md", "local")

    hidden = seeded.get(entry_path(B_ENTRY))
    unknown = seeded.get(entry_path(unknown_key))
    own = seeded.get(entry_path(A_ENTRY))

    assert hidden.status_code == 404
    assert hidden.text == unknown.text
    assert own.status_code == 200


def test_hidden_namespace_filter_matches_nothing(seeded: TestClient) -> None:
    """Ensure filtering on B lists nothing instead of failing."""
    records = seeded.get(f"/api/v1/records?namespace={B}").json()
    entries = seeded.get(f"/api/v1/not-indexed?namespace={B}").json()

    assert (records["total"], records["items"]) == (0, [])
    assert (entries["total"], entries["items"]) == (0, [])


def test_reader_of_a_sees_a(seeded: TestClient) -> None:
    """Ensure the reader of A still finds A's record, facet and entry."""
    records = seeded.get("/api/v1/records").json()
    facets = seeded.get("/api/v1/facets").json()
    entries = seeded.get("/api/v1/not-indexed").json()

    assert [item["adr_uuid"] for item in records["items"]] == [str(A_PUB)]
    assert [namespace["id"] for namespace in facets["namespaces"]] == [A]
    assert [entry["path"] for entry in entries["items"]] == [A_ENTRY.path]


def test_admin_sees_both_namespaces(seeded: TestClient) -> None:
    """Ensure the top-level grant reveals B (control for the scans)."""
    as_user(seeded, sub="admin", roles=("admin",))

    found = {path: leaks(seeded.get(path)) for path in VISIBLE_GETS}
    detail = seeded.get(record_path(B_PUB, namespace=B))

    assert all(found[path] for path in VISIBLE_GETS[:4])
    assert found["/api/v1/sources"] and found["/api/v1/not-indexed"]
    assert detail.status_code == 200
    assert set(sources(seeded)) == {*A_SOURCES, "remote"}


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/records",
        "/api/v1/facets",
        "/api/v1/sources",
        "/api/v1/not-indexed",
        record_path(A_PUB),
        entry_path(A_ENTRY),
    ],
)
def test_caller_without_grant_is_forbidden(
    seeded: TestClient, path: str
) -> None:
    """Ensure a caller without any grant gets 403 on every list route."""
    as_user(seeded, sub="nobody", roles=("nobody",))

    response = seeded.get(path)

    assert response.status_code == 403
    assert response.json()["code"] == "permission_required"


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("reader-a", [(A, ["read"])]),
        ("operator-a", [(A, ["operate"])]),
        ("admin", [(A, ["operate", "read"]), (B, ["operate", "read"])]),
        ("nobody", []),
    ],
)
def test_me_lists_only_granted_namespaces(
    seeded: TestClient, role: str, expected: list[tuple[str, list[str]]]
) -> None:
    """Ensure /me lists the namespaces the caller has a grant on."""
    as_user(seeded, sub=role, roles=(role,))

    body = seeded.get("/api/v1/me").json()

    assert [(ns["id"], ns["permissions"]) for ns in body["namespaces"]] == (
        expected
    )


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/records",
        "/api/v1/facets",
        record_path(A_PUB),
        record_path(A_PUB, "feature"),
        f"{record_path(A_PUB)}/diff",
    ],
)
def test_anonymous_reads_need_a_public_namespace(
    seeded: TestClient, path: str
) -> None:
    """Ensure anonymous reads answer 401 while no namespace is public."""
    seeded.cookies.clear()

    response = seeded.get(path)

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


def test_me_answers_anonymous_without_public_namespace(
    seeded: TestClient,
) -> None:
    """Ensure /me answers an anonymous caller with no namespace."""
    seeded.cookies.clear()

    body = seeded.get("/api/v1/me").json()

    assert (body["signed_in"], body["namespaces"]) == (False, [])
