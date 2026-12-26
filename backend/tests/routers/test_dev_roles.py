"""
Tests for the dev-only ``GET /auth/dev/roles`` (dev sign-in presets).

Real HTTP through the app (its lifespan syncs registrations into the
test database). Each test writes its own ``catalog.yaml`` so both a
two-namespace shape (``admin`` everywhere, ``adr-reader`` in one
namespace, a policy per namespace) and the demo shape
(``reader``/``admin``/``adr-reviewer``) are covered.
"""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import Settings, get_settings
from app.main import create_app

type ClientFactory = Callable[..., TestClient]

#: Two namespaces, each under its own policy; ``admin`` is granted on
#: both by the top-level block, ``adr-reader`` reads ``platform`` only.
LOCAL_CATALOG = """
approval_policies:
  - id: board
    version: 1
    required: true
    reviewers:
      users: ["https://idp.example.com|subject-123"]
      roles: [adr-reviewer]
  - id: payments-board
    version: 1
    reviewers:
      roles: [payments-reviewer, adr-reviewer]
access: {read: [admin], operate: [admin]}
namespaces:
  - id: platform
    title: Platform
    approval_policy: board
    access: {read: [adr-reader]}
  - {id: payments, title: Payments, approval_policy: payments-board}
"""

#: Shape of ``catalog.demo.yaml``.
DEMO_CATALOG = """
approval_policies:
  - id: architecture-board
    version: 1
    required: true
    reviewers:
      users: []
      roles: [adr-reviewer]
access: {read: [admin], operate: [admin]}
namespaces:
  - id: platform
    title: Platform
    approval_policy: architecture-board
    access: {read: [adr-reviewer, reader]}
"""

#: The pseudo-role of every signed-in user, granted and listed as a
#: reviewer role next to real roles.
SIGNED_IN_CATALOG = """
approval_policies:
  - id: board
    version: 1
    reviewers:
      roles: [adr-reviewer, "adriano:signed-in"]
access: {read: [admin, "adriano:signed-in"], operate: [admin]}
namespaces:
  - id: platform
    title: Platform
    approval_policy: board
    access: {read: [adr-reader], operate: ["adriano:signed-in"]}
"""

#: A namespace without an approval policy.
NO_POLICY_CATALOG = """
namespaces:
  - {id: platform, title: Platform, access: {read: [adr-reader]}}
"""


@pytest.fixture
def make_client(
    test_settings: Settings, tmp_path: Path, clean_engine: Engine
) -> Iterator[ClientFactory]:
    """
    Build clients for a given ``catalog.yaml`` text and settings.

    :param test_settings: Base test settings (dev auth enabled).
    :param tmp_path: Pytest temporary directory.
    :param clean_engine: Truncated, migrated engine.
    :returns: A factory ``(catalog_text, **settings_updates) -> client``.
    """
    stack: list[TestClient] = []

    def _make(catalog_text: str, **updates: Any) -> TestClient:
        path = tmp_path / "catalog.yaml"
        path.write_text(catalog_text, encoding="utf-8")
        settings = test_settings.model_copy(
            update={"config_file": str(path), **updates}
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)
        client.__enter__()
        stack.append(client)
        return client

    yield _make
    for client in stack:
        client.__exit__(None, None, None)


def test_roles_route_is_absent_when_dev_auth_is_off(
    make_client: ClientFactory,
) -> None:
    """Ensure /auth/dev/roles is a plain 404 with dev auth disabled."""
    client = make_client(LOCAL_CATALOG, dev_auth_enabled=False)

    response = client.get("/auth/dev/roles")

    assert response.status_code == 404


def test_roles_route_is_absent_without_the_secret(
    make_client: ClientFactory,
) -> None:
    """Ensure /auth/dev/roles is not mounted without a shared secret."""
    client = make_client(
        LOCAL_CATALOG,
        dev_auth_enabled=True,
        dev_shared_secret=None,
        oidc_authority="https://idp.test/realms/adr",
    )

    response = client.get("/auth/dev/roles")

    assert response.status_code == 404


def test_roles_of_the_local_catalog_shape(
    make_client: ClientFactory,
) -> None:
    """Ensure roles, their namespaces and the reviewer roles are listed."""
    client = make_client(LOCAL_CATALOG)

    response = client.get("/auth/dev/roles")

    assert response.status_code == 200
    both = ["operate", "read"]
    assert response.json() == {
        "roles": [
            {
                "name": "admin",
                "permissions": both,
                "namespaces": [
                    {"id": "platform", "permissions": both},
                    {"id": "payments", "permissions": both},
                ],
            },
            {
                "name": "adr-reader",
                "permissions": ["read"],
                "namespaces": [{"id": "platform", "permissions": ["read"]}],
            },
        ],
        "namespaces": [
            {"id": "platform", "reviewer_roles": ["adr-reviewer"]},
            {
                "id": "payments",
                "reviewer_roles": ["adr-reviewer", "payments-reviewer"],
            },
        ],
    }


def test_roles_of_the_demo_catalog_shape(
    make_client: ClientFactory,
) -> None:
    """Ensure a reviewer role that is also granted read is listed twice."""
    client = make_client(DEMO_CATALOG)

    body = client.get("/auth/dev/roles").json()

    read = [{"id": "platform", "permissions": ["read"]}]
    assert body == {
        "roles": [
            {
                "name": "admin",
                "permissions": ["operate", "read"],
                "namespaces": [
                    {"id": "platform", "permissions": ["operate", "read"]}
                ],
            },
            {
                "name": "adr-reviewer",
                "permissions": ["read"],
                "namespaces": read,
            },
            {"name": "reader", "permissions": ["read"], "namespaces": read},
        ],
        "namespaces": [{"id": "platform", "reviewer_roles": ["adr-reviewer"]}],
    }


def test_roles_without_a_policy_have_no_reviewer_roles(
    make_client: ClientFactory,
) -> None:
    """Ensure a namespace without a policy has no reviewer roles."""
    client = make_client(NO_POLICY_CATALOG)

    body = client.get("/auth/dev/roles").json()

    assert body == {
        "roles": [
            {
                "name": "adr-reader",
                "permissions": ["read"],
                "namespaces": [{"id": "platform", "permissions": ["read"]}],
            }
        ],
        "namespaces": [{"id": "platform", "reviewer_roles": []}],
    }


def test_roles_route_needs_no_token(make_client: ClientFactory) -> None:
    """Ensure the dev dialog can list roles before anyone signs in."""
    client = make_client(LOCAL_CATALOG)

    response = client.get(
        "/auth/dev/roles", headers={"Authorization": "Bearer junk"}
    )

    assert response.status_code == 200


def test_roles_never_offer_the_signed_in_pseudo_role(
    make_client: ClientFactory,
) -> None:
    """Ensure adriano:signed-in is no role to pick, wherever it is named."""
    client = make_client(SIGNED_IN_CATALOG)

    body = client.get("/auth/dev/roles").json()

    assert [role["name"] for role in body["roles"]] == ["admin", "adr-reader"]
    assert body["namespaces"] == [
        {"id": "platform", "reviewer_roles": ["adr-reviewer"]}
    ]
