"""
Comparing revisions needs read, also in a public namespace.

The diff route checks the caller's level before it looks the record
up: an anonymous caller gets 401 for any diff URL, a signed-in caller
who sees the namespace only at the published level gets 403 for any
UUID in it, and a namespace the caller cannot see at all answers 404
like an unknown record. The record detail tells the web UI whether a
diff is available.
"""

import pytest
from fastapi.testclient import TestClient

from tests.routers.access.public.support import P_PUB, P
from tests.routers.access.support import A_PUB, UNKNOWN, A, swapped
from tests.routers.approval.support import as_user
from tests.routers.conftest import record_path


def _diff(adr_uuid: object, namespace: str, query: str = "") -> str:
    """
    Build the diff URL of a record.

    :param adr_uuid: The record's UUID.
    :param namespace: Its namespace.
    :param query: Query string, without ``?``.
    :returns: The path.
    """
    path = f"{record_path(adr_uuid, namespace=namespace)}/diff"
    return f"{path}?{query}" if query else path


#: Diff URLs of every kind: a public record, an unknown UUID and a
#: candidate ref in the public namespace, a private record, an unknown
#: UUID in a private namespace and an unknown namespace.
EVERY_DIFF = (
    _diff(P_PUB, P),
    _diff(P_PUB, P, "ref=feature"),
    _diff(UNKNOWN, P),
    _diff(A_PUB, A),
    _diff(UNKNOWN, A),
    _diff(UNKNOWN, "nowhere"),
)


@pytest.mark.parametrize("path", EVERY_DIFF)
def test_anonymous_callers_sign_in_to_compare(
    anonymous: TestClient, path: str
) -> None:
    """Ensure every diff URL answers the same 401 to an anonymous caller."""
    response = anonymous.get(path)
    reference = anonymous.get(_diff(P_PUB, P))

    assert response.status_code == 401
    assert response.json() == {
        "detail": "sign in to compare revisions",
        "code": "not_authenticated",
    }
    assert response.text == reference.text


@pytest.mark.parametrize(
    "path",
    [_diff(P_PUB, P), _diff(P_PUB, P, "ref=feature"), _diff(UNKNOWN, P)],
)
@pytest.mark.parametrize(
    "roles", [("nobody",), ("reader-a",)], ids=["no-grant", "reader-of-a"]
)
def test_published_level_needs_read_to_compare(
    anonymous: TestClient, path: str, roles: tuple[str, ...]
) -> None:
    """Ensure any UUID of a public namespace answers 403 without read."""
    as_user(anonymous, sub="someone", roles=roles)

    response = anonymous.get(path)
    reference = anonymous.get(_diff(UNKNOWN, P))

    assert response.status_code == 403
    assert response.json()["code"] == "permission_required"
    assert "compare revisions" in response.json()["detail"]
    assert response.text == reference.text


def test_invisible_namespace_answers_like_an_unknown_record(
    nobody: TestClient,
) -> None:
    """Ensure a private record's diff is the 404 of an unknown one."""
    hidden = nobody.get(_diff(A_PUB, A))
    unknown = nobody.get(_diff(UNKNOWN, A))

    assert hidden.status_code == 404
    assert hidden.text == swapped(unknown, UNKNOWN, f"{A}:{A_PUB}")
    assert hidden.json()["code"] == "record_not_found"


def test_reader_of_the_public_namespace_compares(
    anonymous: TestClient,
) -> None:
    """Ensure a reader of P gets the diff."""
    as_user(anonymous, sub="admin", roles=("admin",))

    response = anonymous.get(_diff(P_PUB, P))

    assert response.status_code == 200, response.text
    assert response.json()["adr_uuid"] == str(P_PUB)


@pytest.mark.parametrize(
    ("who", "available"),
    [("anonymous", False), ("nobody", False), ("admin", True)],
)
def test_detail_tells_whether_a_diff_is_available(
    anonymous: TestClient, who: str, available: bool
) -> None:
    """Ensure ``diff_available`` follows the caller's level."""
    if who != "anonymous":
        as_user(anonymous, sub=who, roles=(who,))

    detail = anonymous.get(record_path(P_PUB, namespace=P)).json()

    assert detail["diff_available"] is available
