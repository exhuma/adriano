"""
The 404 of a hidden or unknown record tells anonymous callers to sign in.

Every record an anonymous caller cannot see answers like an unknown one
(:data:`~tests.routers.access.public.support.HIDDEN_GETS`), with the
hint "sign in to see more", byte for byte the same for both. Signed-in
callers get the body they always got, without the hint.
"""

import pytest
from fastapi.testclient import TestClient

from app.errors import SIGN_IN_HINT
from tests.routers.access.public.support import HIDDEN_GETS
from tests.routers.access.support import A_PUB, UNKNOWN
from tests.routers.approval.support import as_user
from tests.routers.conftest import record_path

#: Every hidden record and its unknown counterpart, plus a namespace
#: that does not exist.
NOT_FOUND = (
    *(path for pair in HIDDEN_GETS for path in pair),
    record_path(UNKNOWN, namespace="nowhere"),
    record_path(UNKNOWN, "feature", namespace="nowhere"),
)

#: The same for a caller without a grant and for the reader of A, who
#: sees A's record.
SIGNED_IN_NOT_FOUND = [
    *((("nobody",), path) for path in NOT_FOUND),
    *(
        (("reader-a",), path)
        for path in NOT_FOUND
        if path != record_path(A_PUB)
    ),
]


@pytest.mark.parametrize("path", NOT_FOUND)
def test_anonymous_404_says_to_sign_in(
    anonymous: TestClient, path: str
) -> None:
    """Ensure a hidden or unknown record's 404 carries the sign-in hint."""
    response = anonymous.get(path)

    assert response.status_code == 404
    body = response.json()
    assert (body["code"], body["hint"]) == ("record_not_found", SIGN_IN_HINT)
    assert sorted(body) == ["code", "detail", "hint"]


@pytest.mark.parametrize(("roles", "path"), SIGNED_IN_NOT_FOUND)
def test_signed_in_404_has_no_hint(
    anonymous: TestClient, roles: tuple[str, ...], path: str
) -> None:
    """Ensure signed-in callers get the 404 body without a hint."""
    as_user(anonymous, sub="someone", roles=roles)

    response = anonymous.get(path)

    assert response.status_code == 404
    assert sorted(response.json()) == ["code", "detail"]
