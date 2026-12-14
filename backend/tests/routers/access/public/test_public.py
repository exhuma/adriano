"""
What anonymous callers and callers without a grant see of a public namespace.

The data are described in :mod:`tests.routers.access.public.support`.
An anonymous caller (no session cookie) and a signed-in caller without
a grant (``nobody``) both see P at the published level: its published
record and the outcome of its decision, nothing else of P, A or B. The
session-only routes answer 401 to the first and 403 to the second. A
push token grants nothing beyond an anonymous caller.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.routers.access.public.support import (
    HIDDEN_GETS,
    P_ACTOR_DISPLAY,
    P_ACTOR_ISSUER,
    P_ACTOR_SUBJECT,
    P_COMMENT,
    P_ENTRY,
    P_HIDDEN,
    P_PROVENANCE,
    P_PUB,
    P_TITLE,
    P,
    private_leaks,
)
from tests.routers.access.support import (
    A_PUB,
    B_PUB,
    CANARY,
    UNKNOWN,
    A,
    B,
    entry_path,
    swapped,
)
from tests.routers.approval.support import (
    CENTRAL_TOKEN,
    as_user,
    set_push_tokens,
)
from tests.routers.conftest import record_path

#: GET routes that answer the published level of P.
PUBLISHED_GETS = (
    "/api/v1/records",
    f"/api/v1/records?namespace={A}",
    f"/api/v1/records?namespace={B}",
    f"/api/v1/records?q={B_PUB}",
    f"/api/v1/records?q={CANARY}",
    "/api/v1/records?q=Alpha",
    f"/api/v1/records?q={P_HIDDEN}",
    "/api/v1/facets",
    "/api/v1/me",
    record_path(P_PUB, namespace=P),
    record_path(P_PUB, "local", namespace=P),
)

#: GET routes whose answer a push token of A must not change: P's
#: published level, a record of A and a session-only route.
PUSH_TOKEN_GETS = (
    "/api/v1/records",
    "/api/v1/me",
    record_path(P_PUB, namespace=P),
    record_path(A_PUB),
    "/api/v1/sources",
)

#: Routes that need a session, with their method.
SESSION_ONLY = (
    ("GET", "/api/v1/sources"),
    ("GET", "/api/v1/not-indexed"),
    ("GET", entry_path(P_ENTRY)),
    ("POST", f"/api/v1/ns/{P}/sources/jobs"),
    ("GET", f"/api/v1/ns/{P}/sources/jobs/{UNKNOWN}"),
    ("GET", "/api/v1/sources/runners"),
    ("POST", f"{record_path(P_PUB, namespace=P)}/decisions"),
)


@pytest.fixture(autouse=True)
def push_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Export the test push tokens before any client starts.

    :param monkeypatch: Pytest monkeypatch.
    """
    set_push_tokens(monkeypatch)


@pytest.mark.parametrize("path", PUBLISHED_GETS)
def test_anonymous_sees_nothing_private(
    anonymous: TestClient, path: str
) -> None:
    """Ensure no answer to an anonymous caller holds a private canary."""
    response = anonymous.get(path)

    assert response.status_code == 200, response.text
    assert private_leaks(response) == []


@pytest.mark.parametrize("path", PUBLISHED_GETS)
def test_caller_without_grant_sees_nothing_private(
    nobody: TestClient, path: str
) -> None:
    """Ensure no answer to a caller without grant holds a private canary."""
    response = nobody.get(path)

    assert response.status_code == 200, response.text
    assert private_leaks(response) == []


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_level_shows_the_published_record(
    who: str, request: pytest.FixtureRequest
) -> None:
    """Ensure search, facets and the detail show P's published record."""
    client: TestClient = request.getfixturevalue(who)

    records = client.get("/api/v1/records").json()
    facets = client.get("/api/v1/facets").json()
    detail = client.get(record_path(P_PUB, namespace=P)).json()

    assert [item["adr_uuid"] for item in records["items"]] == [str(P_PUB)]
    assert [namespace["id"] for namespace in facets["namespaces"]] == [P]
    assert detail["metadata"]["title"] == P_TITLE


@pytest.mark.parametrize(("hidden", "unknown"), HIDDEN_GETS)
def test_hidden_rows_are_unknown_to_anonymous(
    anonymous: TestClient, hidden: str, unknown: str
) -> None:
    """Ensure private rows and P's candidates answer like unknown ones."""
    hidden_response = anonymous.get(hidden)
    unknown_response = anonymous.get(unknown)

    parts = hidden.split("/")
    namespace, adr_uuid = parts[4], parts[6]
    assert hidden_response.status_code == 404
    assert hidden_response.text == swapped(
        unknown_response, UNKNOWN, f"{namespace}:{adr_uuid}", namespace
    )


@pytest.mark.parametrize("path", PUSH_TOKEN_GETS)
def test_push_token_grants_nothing_beyond_anonymous(
    anonymous: TestClient, path: str
) -> None:
    """Ensure a push token of A reads exactly what an anonymous caller does."""
    token = {"Authorization": f"Bearer {CENTRAL_TOKEN}"}

    with_token = anonymous.get(path, headers=token)
    without = anonymous.get(path)

    assert (with_token.status_code, with_token.text) == (
        without.status_code,
        without.text,
    )


def test_push_token_is_accepted_by_intake(anonymous: TestClient) -> None:
    """Ensure the token of these tests is a valid one (control)."""
    token = {"Authorization": f"Bearer {CENTRAL_TOKEN}"}

    response = anonymous.post("/api/v1/candidates", json={}, headers=token)

    assert response.status_code == 422


@pytest.mark.parametrize(("method", "path"), SESSION_ONLY)
def test_session_only_routes_refuse_anonymous(
    anonymous: TestClient, method: str, path: str
) -> None:
    """Ensure every session-only route answers 401 without a session."""
    response = anonymous.request(method, path, json={"action": "accepted"})

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/sources",
        "/api/v1/sources/runners",
        "/api/v1/not-indexed",
        entry_path(P_ENTRY),
    ],
)
def test_session_only_reads_refuse_caller_without_grant(
    nobody: TestClient, path: str
) -> None:
    """Ensure the published level grants nothing on session-only reads."""
    response = nobody.get(path)

    assert response.status_code == 403
    assert response.json()["code"] == "permission_required"


def test_caller_without_grant_cannot_decide_a_public_record(
    nobody: TestClient,
) -> None:
    """Ensure deciding needs read somewhere, whatever is public."""
    response = nobody.post(
        f"{record_path(P_PUB, namespace=P)}/decisions",
        json={"action": "accepted"},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "permission_required"


def test_reader_elsewhere_cannot_decide_a_public_record(
    anonymous: TestClient,
) -> None:
    """Ensure the reader of A deciding P's record finds an unknown record."""
    as_user(anonymous, sub="reader", roles=("reader-a",))
    body = {"action": "accepted"}

    hidden = anonymous.post(
        f"{record_path(P_PUB, namespace=P)}/decisions", json=body
    )
    unknown = anonymous.post(
        f"{record_path(UNKNOWN, namespace=P)}/decisions", json=body
    )

    assert hidden.status_code == 404
    assert hidden.text == swapped(unknown, UNKNOWN, f"{P}:{P_PUB}", P)


def _open_entry(reason: str) -> dict[str, Any]:
    """
    Build the ``/me`` entry of P for a caller without a grant.

    :param reason: Why the caller cannot decide there.
    :returns: The expected JSON object.
    """
    return {
        "id": P,
        "title": "Open",
        "public": True,
        "permissions": [],
        "reviewer": {"eligible": False, "reason": reason},
    }


def test_me_answers_anonymous_callers(anonymous: TestClient) -> None:
    """Ensure /me describes an anonymous caller and the public namespace."""
    response = anonymous.get("/api/v1/me")

    assert response.status_code == 200
    assert response.json() == {
        "signed_in": False,
        "issuer": None,
        "subject": None,
        "display": None,
        "email": None,
        "roles": [],
        "namespaces": [
            _open_entry("not signed in: sign in as a reviewer to decide")
        ],
    }


def test_me_lists_public_namespaces_without_grant(nobody: TestClient) -> None:
    """Ensure a signed-in caller sees public namespaces they lack grants on."""
    body = nobody.get("/api/v1/me").json()

    assert body["signed_in"] is True
    assert body["subject"] == "nobody"
    assert body["namespaces"] == [
        _open_entry("no read access to this namespace; deciding needs read")
    ]


def test_me_marks_public_namespaces_for_readers(anonymous: TestClient) -> None:
    """Ensure an admin's /me flags only P as public, with full grants."""
    as_user(anonymous, sub="admin", roles=("admin",))

    body = anonymous.get("/api/v1/me").json()

    assert [
        (ns["id"], ns["public"], ns["permissions"]) for ns in body["namespaces"]
    ] == [
        (A, False, ["operate", "read"]),
        (B, False, ["operate", "read"]),
        (P, True, ["operate", "read"]),
    ]


def test_reader_of_p_sees_what_the_published_level_hides(
    anonymous: TestClient,
) -> None:
    """Ensure the canaries of P are in its detail for a reader (control)."""
    as_user(anonymous, sub="admin", roles=("admin",))

    response = anonymous.get(record_path(P_PUB, namespace=P))

    assert response.status_code == 200
    shown = [
        P_ACTOR_ISSUER,
        P_ACTOR_SUBJECT,
        P_ACTOR_DISPLAY,
        P_COMMENT,
        P_PROVENANCE,
        f"{P_HIDDEN} candidate",
    ]
    assert [canary for canary in shown if canary not in response.text] == []
