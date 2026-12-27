"""
Helpers for authenticated test requests.

- :func:`https_client` builds a :class:`TestClient` on
  ``https://testserver`` (so the ``Secure`` session cookie is sent)
  that adds the ``X-CSRF-Protection: 1`` header to unsafe requests.
- :func:`client_factory` builds the ``make_client`` fixtures of the
  router test packages (custom settings).
- :func:`sign_in` makes a client a signed-in user. It stores a real
  session of the sign-in library, as if the identity provider had just
  let the user in, so every request goes through the library's cookie
  and CSRF checks. ``tests/routers/test_sign_in.py`` covers the way
  through the provider.

:data:`SIGN_IN_SETTINGS` are throwaway values used only by the test
suite. Their provider does not exist, so no test can reach one.
"""

import contextlib
import datetime
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import sessionmaker
from turnstile.cipher import Cipher
from turnstile.provider import Provider, ProviderSettings
from turnstile.sessions import Lifetimes, Sessions, SignedIn
from turnstile.web import CSRF_HEADER

from app.config import Settings, get_settings
from app.database import get_engine
from app.main import create_app

#: Encryption key of the test settings (tests only).
TEST_ENCRYPTION_KEY = "c26RjuiSkW-H31dbUTEt_ELLnCSNmUjhxoMLsnRrJIU="

#: A complete sign-in configuration, by settings field.
SIGN_IN_SETTINGS: Mapping[str, Any] = {
    "oidc_issuer": "https://idp.invalid/realms/adr",
    "oidc_audience": "adriano",
    "oidc_client_id": "adriano-web",
    "oidc_client_secret": SecretStr("test-only-client-secret"),
    "oidc_roles_claim": "roles",
    "encryption_key": SecretStr(TEST_ENCRYPTION_KEY),
}

#: Base URL of every test client (``Secure`` cookies need https).
BASE_URL = "https://testserver"

#: The documented cookie name. Deliberately literal: tests pin it.
SESSION_COOKIE = "__Host-adriano-session"

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

type ClientFactory = Callable[..., TestClient]


def _add_csrf_header(request: httpx.Request) -> None:
    """
    Add the CSRF header to unsafe requests that do not set it.

    :param request: The outgoing request.
    """
    if request.method in UNSAFE_METHODS and CSRF_HEADER not in request.headers:
        request.headers[CSRF_HEADER] = "1"


def https_client(app: FastAPI, *, csrf: bool = True) -> TestClient:
    """
    Build an un-entered https test client.

    :param app: The application.
    :param csrf: Add the CSRF header to unsafe requests.
    :returns: The client.
    """
    client = TestClient(app, base_url=BASE_URL)
    if csrf:
        client.event_hooks = {"request": [_add_csrf_header], "response": []}
    return client


@contextlib.contextmanager
def client_factory(
    base_settings: Settings, catalog_file: Path
) -> Iterator[ClientFactory]:
    """
    Build https clients of apps with custom settings.

    Entered clients are exited when the context ends.

    :param base_settings: Base test settings.
    :param catalog_file: The router tests' ``catalog.yaml``.
    :returns: A factory ``(csrf=True, **settings_updates) -> client``.
    """
    stack: list[TestClient] = []

    def _make(*, csrf: bool = True, **updates: Any) -> TestClient:
        settings = base_settings.model_copy(
            update={"config_file": str(catalog_file), **updates}
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        client = https_client(app, csrf=csrf)
        client.__enter__()
        stack.append(client)
        return client

    try:
        yield _make
    finally:
        for client in stack:
            client.__exit__(None, None, None)


def _sessions() -> Sessions:
    """
    Open the session storage that the test apps read.

    :returns: The sessions of the test database.
    """
    # Imported late: the conftest needs this module to build its settings.
    from tests.conftest import TEST_DATABASE_URL

    provider = ProviderSettings(
        issuer=SIGN_IN_SETTINGS["oidc_issuer"],
        audience=SIGN_IN_SETTINGS["oidc_audience"],
        client_id=SIGN_IN_SETTINGS["oidc_client_id"],
        client_secret=SIGN_IN_SETTINGS["oidc_client_secret"].get_secret_value(),
    )
    return Sessions(
        sessionmaker(get_engine(TEST_DATABASE_URL)),
        Cipher(TEST_ENCRYPTION_KEY),
        Provider(provider),
        Lifetimes(),
    )


def sign_in(
    client: TestClient,
    *,
    sub: str = "tester",
    roles: Sequence[str] = (),
    name: str | None = "Test User",
    email: str | None = "tester@example.com",
) -> str:
    """
    Sign *client* in (replacing any other user).

    :param client: A client of an app with :data:`SIGN_IN_SETTINGS`.
    :param sub: Name of the user at the provider; the same name is the
        same user.
    :param roles: Roles.
    :param name: Display name.
    :param email: Email.
    :returns: The session cookie value.
    """
    tomorrow = datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=1)
    profile = {"name": name, "email": email}
    claims = {
        "iss": SIGN_IN_SETTINGS["oidc_issuer"],
        "sub": sub,
        "exp": int(tomorrow.timestamp()),
        "roles": list(roles),
        **{key: value for key, value in profile.items() if value is not None},
    }
    cookie = _sessions().start(
        SignedIn(claims=claims, refresh_token="", id_token="")
    )
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, cookie)
    return cookie
