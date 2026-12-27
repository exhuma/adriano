"""
What the reader of A sees of B's records, decisions and entries.

The GET routes under ``/api/v1`` are scanned as the reader of A, with
query variants the access matrix does not send
(:mod:`tests.routers.test_access_matrix` scans every route and keeps
its table complete): no answer may contain a canary of B, and B's
record, candidate, diff, decision target and Not indexed entry answer
exactly like unknown ones.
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
from tests.support.catalog import source_id as id_of

#: GET routes answered for the reader of A, with what B must not leak.
VISIBLE_GETS = (
    "/api/v1/records",
    f"/api/v1/records?space={B}",
    f"/api/v1/records?q={B_PUB}",
    f"/api/v1/records?q={CANARY}",
    "/api/v1/facets",
    "/api/v1/sources",
    "/api/v1/not-indexed",
    f"/api/v1/not-indexed?space={B}",
    f"/api/v1/not-indexed?source_id={id_of('remote')}",
    "/api/v1/me",
    record_path(A_PUB),
    f"{record_path(A_PUB)}/diff",
)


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
        "source_space": B,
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
            "target_space": B,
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
    as_user(seeded, sub="manager", roles=("manager",))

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


def test_hidden_decision_target_is_an_unknown_record(
    seeded: TestClient,
) -> None:
    """Ensure deciding on B's record answers like an unknown record."""
    body = {"action": "accepted"}

    hidden = seeded.post(f"{record_path(B_PUB, space=B)}/decisions", json=body)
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
    unknown_key = NotIndexedKey(
        id_of("central"), "platform", "doc/none.md", "local"
    )

    hidden = seeded.get(entry_path(B_ENTRY))
    unknown = seeded.get(entry_path(unknown_key))
    own = seeded.get(entry_path(A_ENTRY))

    assert hidden.status_code == 404
    assert hidden.text == unknown.text
    assert own.status_code == 200


def test_hidden_space_filter_matches_nothing(seeded: TestClient) -> None:
    """Ensure filtering on B lists nothing instead of failing."""
    records = seeded.get(f"/api/v1/records?space={B}").json()
    entries = seeded.get(f"/api/v1/not-indexed?space={B}").json()

    assert (records["total"], records["items"]) == (0, [])
    assert (entries["total"], entries["items"]) == (0, [])


def test_reader_of_a_sees_a(seeded: TestClient) -> None:
    """Ensure the reader of A still finds A's record, facet and entry."""
    records = seeded.get("/api/v1/records").json()
    facets = seeded.get("/api/v1/facets").json()
    entries = seeded.get("/api/v1/not-indexed").json()

    assert [item["adr_uuid"] for item in records["items"]] == [str(A_PUB)]
    assert [space["slug"] for space in facets["spaces"]] == [A]
    assert [entry["path"] for entry in entries["items"]] == [A_ENTRY.path]


def test_admin_sees_both_spaces(seeded: TestClient) -> None:
    """Ensure a permission in B reveals it (control for the scans)."""
    as_user(seeded, sub="manager", roles=("manager",))

    found = {path: leaks(seeded.get(path)) for path in VISIBLE_GETS}
    detail = seeded.get(record_path(B_PUB, space=B))

    assert all(found[path] for path in VISIBLE_GETS[:4])
    assert found["/api/v1/sources"] and found["/api/v1/not-indexed"]
    assert detail.status_code == 200
    assert set(sources(seeded)) == {*A_SOURCES, "remote"}


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        ("reader-a", [(A, ["read"])]),
        ("manager-a", [(A, ["manage", "read"])]),
        ("manager", [(B, ["manage", "read"]), (A, ["manage", "read"])]),
        ("nobody", []),
    ],
)
def test_me_lists_only_granted_spaces(
    seeded: TestClient, role: str, expected: list[tuple[str, list[str]]]
) -> None:
    """Ensure /me lists the spaces the caller has a grant on."""
    as_user(seeded, sub=role, roles=(role,))

    body = seeded.get("/api/v1/me").json()

    assert [(ns["slug"], ns["permissions"]) for ns in body["spaces"]] == (
        expected
    )


def test_me_answers_anonymous_without_public_space(
    seeded: TestClient,
) -> None:
    """Ensure /me answers an anonymous caller with no space."""
    seeded.cookies.clear()

    body = seeded.get("/api/v1/me").json()

    assert (body["signed_in"], body["spaces"]) == (False, [])
