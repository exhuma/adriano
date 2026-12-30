"""
Tests of how Adriano uses the sign-in library.

They go the real way: a browser signs in at a fake identity provider,
its cookie and an agent's token call Adriano's routes. The library has
its own tests for the sign-in itself.
"""

import datetime
import functools
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import SESSION_COOKIE, ClientFactory, client_factory
from tests.fake_provider import FakeProvider, running
from tests.routers.conftest import adr, record_path, seed
from tests.support.catalog import source_id as id_of

ADR = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000001")
SYNC = f"/api/v1/spaces/test/sources/{id_of('central')}/sync"


@pytest.fixture
def provider() -> Iterator[FakeProvider]:
    """
    Run an identity provider whose user may read, manage and review.

    :returns: The provider.
    """
    profile = {
        "sub": "rita-1",
        "name": "Rita",
        "email": "rita@example.com",
        "realm_access": {"roles": ["admin", "manager", "adr-reviewer"]},
    }
    with running(profile) as fake:
        yield fake


@pytest.fixture
def make_browser(
    provider: FakeProvider,
    test_settings: Settings,
    clean_engine: Engine,
) -> Iterator[ClientFactory]:
    """
    Build clients that add no CSRF header, for apps of the provider.

    :param provider: The identity provider.
    :param test_settings: Base test settings.
    :param clean_engine: Truncated, migrated engine.
    :returns: A factory ``(**settings_updates) -> client``, signed out.
    """
    with client_factory(test_settings) as make_client:
        yield functools.partial(
            make_client,
            csrf=False,
            oidc_issuer=provider.issuer,
            oidc_roles_claim="realm_access.roles",
            oidc_admin_roles=frozenset({"admin"}),
        )


@pytest.fixture
def browser(make_browser: ClientFactory) -> TestClient:
    """
    Build a client with the default session lifetimes.

    :param make_browser: The client factory.
    :returns: The client, signed out.
    """
    return make_browser()


def _sign_in(browser: TestClient, provider: FakeProvider) -> None:
    """
    Sign in at the provider and come back.

    :param browser: The client.
    :param provider: The identity provider.
    """
    begin = browser.get("/auth/login", follow_redirects=False)
    back = browser.get(
        "/auth/callback", params=provider.approve(begin.headers["location"])
    )
    assert back.status_code == 200, back.text


def _agent(browser: TestClient) -> dict[str, str]:
    """
    Create an agent token as the signed-in user, then sign out.

    :param browser: A signed-in client.
    :returns: The headers of the agent's requests.
    """
    created = browser.post(
        "/auth/tokens",
        json={"name": "helper"},
        headers={"X-CSRF-Protection": "1"},
    )
    assert created.status_code == 201, created.text
    browser.cookies.clear()
    return {"Authorization": f"Bearer {created.json()['token']}"}


def test_signing_in_at_the_provider_gives_the_users_permissions(
    browser: TestClient, provider: FakeProvider
) -> None:
    """Ensure the callback's session is the user with their token's roles."""
    _sign_in(browser, provider)

    me = browser.get("/api/v1/me").json()
    session = browser.get("/auth/session").json()

    assert (me["display"], me["email"]) == ("Rita", "rita@example.com")
    assert me["roles"] == ["admin", "adr-reviewer", "manager"]
    assert me["spaces"][0]["permissions"] == ["manage", "read", "review"]
    assert (session["id"], session["is_admin"]) == (me["id"], True)


def test_only_people_with_a_configured_role_get_in(
    make_browser: ClientFactory, provider: FakeProvider
) -> None:
    """Ensure somebody without the role gets no session, and an admin one."""
    browser = make_browser(
        oidc_sign_in_roles=frozenset({"staff"}), oidc_admin_roles=frozenset()
    )
    begin = browser.get("/auth/login", follow_redirects=False)
    refused = browser.get(
        "/auth/callback", params=provider.approve(begin.headers["location"])
    )
    assert refused.status_code == 403
    assert not browser.get("/auth/session").json()["signed_in"]

    _sign_in(
        make_browser(oidc_sign_in_roles=frozenset({"staff"})),
        provider,
    )


@pytest.mark.parametrize(
    "lifetimes",
    [{"session_idle_minutes": 60}, {"session_max_hours": 1}],
    ids=["idle", "longest"],
)
def test_the_settings_limit_the_session(
    make_browser: ClientFactory,
    provider: FakeProvider,
    lifetimes: dict[str, int],
) -> None:
    """Ensure each lifetime setting ends a session after one hour."""
    browser = make_browser(**lifetimes)
    _sign_in(browser, provider)

    session = browser.get("/auth/session").json()

    ends = datetime.datetime.fromisoformat(session["expires_at"])
    left = ends - datetime.datetime.now(datetime.UTC)
    assert left <= datetime.timedelta(hours=1)


def test_a_write_without_the_csrf_header_is_refused(
    browser: TestClient, provider: FakeProvider
) -> None:
    """Ensure another website cannot use the session cookie to write."""
    _sign_in(browser, provider)

    refused = browser.post(SYNC)
    accepted = browser.post(SYNC, headers={"X-CSRF-Protection": "1"})

    assert (refused.status_code, refused.json()["code"]) == (403, "cross_site")
    assert "detail" in refused.json()
    assert accepted.status_code == 204


def test_an_agent_reads_but_never_decides_or_syncs(
    browser: TestClient, provider: FakeProvider, clean_engine: Engine
) -> None:
    """Ensure a token reads what its owner reads and changes nothing."""
    store_provider = PostgresStoreProvider(sessionmaker(clean_engine))
    with store_provider.unit_of_work() as store:
        seed(store, content=adr(ADR))
    _sign_in(browser, provider)
    in_person = browser.get(record_path(ADR)).json()
    agent = _agent(browser)

    read = browser.get(record_path(ADR), headers=agent)
    decided = browser.post(
        f"{record_path(ADR)}/decisions",
        json={"action": "accepted"},
        headers=agent,
    )
    synced = browser.post(SYNC, headers=agent)

    assert in_person["approval"]["can_decide"] is True
    assert read.status_code == 200
    assert read.json()["approval"]["can_decide"] is False
    assert (decided.status_code, decided.json()["code"]) == (403, "forbidden")
    assert (synced.status_code, synced.json()["code"]) == (403, "forbidden")


@pytest.mark.parametrize(
    "headers",
    [
        {"Cookie": f"{SESSION_COOKIE}=unknown"},
        {"Authorization": "Bearer unknown"},
    ],
    ids=["cookie", "token"],
)
def test_invalid_credentials_are_not_an_anonymous_visit(
    browser: TestClient, headers: dict[str, str]
) -> None:
    """Ensure an ended session answers 401, so the browser signs in again."""
    response = browser.get("/api/v1/me", headers=headers)

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"
