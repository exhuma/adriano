"""
The 404 of a hidden or unknown record tells anonymous callers to sign in.

Which callers get the hint, and that hidden records answer byte for
byte like unknown ones, is checked for every route by the access
matrix (:mod:`tests.routers.test_access_matrix`). This module pins the
shape of the body.
"""

from fastapi.testclient import TestClient

from app.errors import SIGN_IN_HINT
from tests.routers.access.support import A_PUB
from tests.routers.approval.support import as_user
from tests.routers.conftest import record_path


def test_not_found_body_has_a_hint_for_anonymous_callers_only(
    anonymous: TestClient,
) -> None:
    """Ensure the hint is in the 404 body of anonymous callers alone."""
    path = record_path(A_PUB)

    signed_out = anonymous.get(path)
    as_user(anonymous, sub="someone", roles=("nobody",))
    signed_in = anonymous.get(path)

    assert signed_out.status_code == signed_in.status_code == 404
    body = signed_out.json()
    assert (body["code"], body["hint"]) == ("record_not_found", SIGN_IN_HINT)
    assert sorted(body) == ["code", "detail", "hint"]
    assert signed_in.json()["code"] == "record_not_found"
    assert sorted(signed_in.json()) == ["code", "detail"]
