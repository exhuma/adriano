"""
Tests for callers without a permission and for ``GET /api/v1/me``.

What each permission allows is checked for every route by the access
matrix (:mod:`tests.routers.test_access_matrix`).
"""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from tests.auth_helpers import sign_in

type AsRoles = Callable[..., None]


@pytest.fixture
def as_roles(client: TestClient) -> AsRoles:
    """
    Sign the client in with other roles.

    :param client: The test client.
    :returns: ``as_roles(*roles)``.
    """

    def _switch(*roles: str) -> None:
        sign_in(client, roles=roles)

    return _switch


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/records",
        "/api/v1/facets",
        "/api/v1/not-indexed",
    ],
)
def test_roles_without_read_are_forbidden(
    client: TestClient, as_roles: AsRoles, path: str
) -> None:
    """Ensure a caller whose roles no space links cannot browse (403)."""
    as_roles("unknown-role")

    response = client.get(path)

    assert response.status_code == 403
    assert response.json()["code"] == "permission_required"
    assert "'read'" in response.json()["detail"]


def test_me_describes_the_caller(client: TestClient) -> None:
    """Ensure /me returns identity, permissions and reviewer status."""
    response = client.get("/api/v1/me")

    assert response.status_code == 200
    body = response.json()
    reason = body["spaces"][0]["reviewer"]["reason"]
    assert body == {
        "signed_in": True,
        "id": body["id"],
        "display": "Test User",
        "email": "tester@example.com",
        "roles": ["manager"],
        "is_admin": False,
        "may_create_spaces": True,
        "spaces": [
            {
                "slug": "test",
                "name": "Test",
                "description": "",
                "visibility": "members",
                "approval_required": True,
                "allow_self_approval": False,
                "accepts_shared_runners": True,
                "permissions": ["manage", "read"],
                "reviewer": {"eligible": False, "reason": reason},
            }
        ],
    }
    assert body["id"]
    assert "permission to review" in reason


def test_me_reports_reviewer_eligibility(
    client: TestClient, as_roles: AsRoles
) -> None:
    """Ensure the permission to review makes /me report it."""
    as_roles("adr-reviewer")

    body = client.get("/api/v1/me").json()

    assert body["spaces"][0]["permissions"] == ["read", "review"]
    assert body["spaces"][0]["reviewer"]["eligible"] is True


def test_me_needs_no_permission(client: TestClient, as_roles: AsRoles) -> None:
    """Ensure a user without roles can still read /me."""
    as_roles()

    response = client.get("/api/v1/me")

    assert response.status_code == 200
    assert response.json()["roles"] == []
    assert response.json()["spaces"] == []
