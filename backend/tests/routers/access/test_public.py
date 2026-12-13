"""
What anonymous callers and callers without a grant see of a public namespace.

Namespace ``open`` (P, registration ``opensrc``) is public; ``test``
(A) and ``second`` (B) stay private, with the data of
:mod:`tests.routers.access.support`. P holds a published record, a
candidate of it, a candidate-only draft, a Not indexed entry and a
poll error. Only the published record is visible at the published
level, so the rest of P carries the canary :data:`P_HIDDEN`; every
canary of A and B (:data:`PRIVATE`) must stay hidden as well.

An anonymous caller (no session cookie) and a signed-in caller without
a grant (``nobody``) both see P at the published level. The
session-only routes answer 401 to the first and 403 to the second.

P holds no decision: what the published level shows of decisions comes
with their redaction.
"""

import datetime
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.domain.issues import IssueCode, error
from app.storage.port import (
    IntakeKind,
    NotIndexedKey,
    NotIndexedWrite,
    PollStatus,
    RecordState,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.support import (
    A_ERROR,
    A_PUB,
    ACCESS,
    B_DRAFT,
    B_PUB,
    CANARIES,
    CANARY,
    GRANTS,
    UNKNOWN,
    A,
    B,
    entry_path,
    leaks,
)
from tests.routers.approval.support import as_user, catalog_yaml
from tests.routers.conftest import adr, record_path, seed

P = "open"
P_PUB = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000001")
P_DRAFT = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000002")
P_HIDDEN = "OPEN-HIDDEN"
P_TITLE = "Open decision"
P_ENTRY = NotIndexedKey(
    "opensrc", "platform", f"doc/{P_HIDDEN}-dup.md", "local"
)

#: Strings of A, B and the hidden rows of P that must never reach a
#: caller who sees P at the published level only.
PRIVATE = (
    *CANARIES,
    str(A_PUB),
    "Alpha",
    A_ERROR,
    '"test"',
    '"Test"',
    '"central"',
    '"pollonly"',
    P_HIDDEN,
    str(P_DRAFT),
)

OPEN_NAMESPACE = """  - id: open
    title: Open
    approval_policy: global
    access: {public: true}
"""
OPEN_SOURCE = """  - id: opensrc
    namespace: open
    type: filesystem
    root: {root}
    published_ref: local
"""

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
)

#: Rows hidden at the published level, each with its unknown
#: counterpart in the same namespace.
HIDDEN_GETS = (
    (record_path(A_PUB), record_path(UNKNOWN)),
    (record_path(B_PUB, namespace=B), record_path(UNKNOWN, namespace=B)),
    (record_path(B_DRAFT, namespace=B), record_path(UNKNOWN, namespace=B)),
    (
        record_path(P_PUB, "feature", namespace=P),
        record_path(UNKNOWN, "feature", namespace=P),
    ),
    (record_path(P_DRAFT, namespace=P), record_path(UNKNOWN, namespace=P)),
    (f"{record_path(A_PUB)}/diff", f"{record_path(UNKNOWN)}/diff"),
)

#: Routes that need a session, with their method.
SESSION_ONLY = (
    ("GET", "/api/v1/sources"),
    ("GET", "/api/v1/not-indexed"),
    ("GET", entry_path(P_ENTRY)),
    ("POST", "/api/v1/sources/poll"),
    ("POST", "/api/v1/sources/opensrc/poll"),
    ("POST", f"{record_path(P_PUB, namespace=P)}/decisions"),
)


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    """
    Write the catalog of A and B plus the public namespace P.

    :param tmp_path: Pytest temporary directory.
    :returns: The file path.
    """
    root = tmp_path / "root"
    root.mkdir()
    text = catalog_yaml(
        root, second="global", access=ACCESS, namespace_access=GRANTS
    )
    assert text.count("\nsources:\n") == 1
    assert text.count("\napproval_policies:") == 1
    text = text.replace("\nsources:\n", f"{OPEN_NAMESPACE}\nsources:\n")
    text = text.replace(
        "\napproval_policies:",
        OPEN_SOURCE.format(root=root) + "\napproval_policies:",
    )
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _seed_open(provider: PostgresStoreProvider) -> None:
    """
    Store P's published record, its hidden rows, entry and poll error.

    :param provider: Store provider.
    """
    with provider.lock_registration("opensrc") as store:
        seed(store, source_id="opensrc", content=adr(P_PUB, title=P_TITLE))
        seed(
            store,
            source_id="opensrc",
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(P_PUB, title=f"{P_HIDDEN} candidate"),
        )
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/draft.md",
            ref="draft",
            kind=RecordState.CANDIDATE,
            content=adr(P_DRAFT, title=f"{P_HIDDEN} draft"),
        )
    with provider.unit_of_work() as store:
        store.put_not_indexed(
            NotIndexedWrite(
                key=P_ENTRY,
                namespace=P,
                origin=IntakeKind.POLL,
                reasons=(error(IssueCode.DUPLICATE_UUID, P_ENTRY.path),),
                holder_uuid=P_PUB,
            )
        )
        store.update_poll_status(
            "opensrc",
            PollStatus.FAILED,
            datetime.datetime.now(datetime.UTC),
            {"message": f"{P_HIDDEN} opensrc is broken"},
        )


@pytest.fixture
def anonymous(
    seeded: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Store the rows of A, B and P, then drop the session cookie.

    :param seeded: Client with A's and B's rows stored.
    :param provider: Store provider.
    :returns: The client, without a session.
    """
    _seed_open(provider)
    seeded.cookies.clear()
    return seeded


@pytest.fixture
def nobody(anonymous: TestClient) -> TestClient:
    """
    Sign in without any grant.

    :param anonymous: Client with every row stored.
    :returns: The client, as ``nobody``.
    """
    as_user(anonymous, sub="nobody", roles=("nobody",))
    return anonymous


def private_leaks(response: Response) -> list[str]:
    """
    Find what a published-level caller must not see in a response.

    :param response: The response.
    :returns: The canaries it contains.
    """
    return leaks(response, PRIVATE)


def same_as_unknown(hidden: Response, unknown: Response, path: str) -> bool:
    """
    Tell whether a hidden row's 404 is the unknown row's, but for its id.

    :param hidden: The answer for the hidden row.
    :param unknown: The answer for :data:`UNKNOWN` in the same namespace.
    :param path: The hidden row's path (its UUID is the fifth segment
        after the leading slash).
    :returns: Whether the bodies match.
    """
    hidden_uuid = path.split("/")[6]
    expected = unknown.text.replace(str(UNKNOWN), hidden_uuid)
    return hidden.status_code == 404 and hidden.text == expected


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

    assert same_as_unknown(hidden_response, unknown_response, hidden)


@pytest.mark.parametrize(("method", "path"), SESSION_ONLY)
def test_session_only_routes_refuse_anonymous(
    anonymous: TestClient, method: str, path: str
) -> None:
    """Ensure every session-only route answers 401 without a session."""
    response = anonymous.request(method, path, json={"action": "accepted"})

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


@pytest.mark.parametrize(
    "path", ["/api/v1/sources", "/api/v1/not-indexed", entry_path(P_ENTRY)]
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
    assert hidden.text == unknown.text.replace(str(UNKNOWN), str(P_PUB))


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
