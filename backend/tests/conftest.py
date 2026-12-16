"""Shared pytest fixtures for the adriano backend test suite.

Tests always run against ``ADRIANO_TEST_DATABASE_URL``, never against
the development database, so the dependency-overridden settings
object for the FastAPI test client always point at the test
database.

Auth: test settings never use OIDC (no IdP calls) and enable the
dev-only login with :data:`tests.auth_helpers.TEST_DEV_SECRET` and
:data:`tests.auth_helpers.TEST_SESSION_KEY`, throwaway values that exist
only in the test suite. Clients talk to ``https://testserver`` (so the
``Secure`` session cookie is sent) and add the CSRF header to unsafe
requests (:func:`tests.auth_helpers.https_client`).

``ADRIANO_DATABASE_URL`` is required by the settings and ``app.main``
builds the application at import time, so it defaults to the test
database DSN here, before any ``app`` import.
"""

import os
from collections.abc import Iterator
from pathlib import Path

TEST_DATABASE_URL = os.environ.get(
    "ADRIANO_TEST_DATABASE_URL",
    "postgresql://adriano:adriano@localhost:55432/adriano_test",
)
os.environ.setdefault("ADRIANO_DATABASE_URL", TEST_DATABASE_URL)

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import SecretStr  # noqa: E402

from app.config import Settings, get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage.postgres.poll_jobs import POLL_JOB_CHANNEL  # noqa: E402
from tests.auth_helpers import (  # noqa: E402
    TEST_DEV_SECRET,
    TEST_SESSION_KEY,
    https_client,
)
from tests.storage.conftest import database_url_for_tests  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate_source_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Remove source secret env vars a developer may have exported.

    Tests that read ``os.environ`` (via the composition root) must not
    depend on the developer's shell, e.g. an exported GitLab token.
    """
    for name in list(os.environ):
        if name.startswith(("ADRIANO_GITLAB_TOKEN", "ADRIANO_PUSH_TOKEN")):
            monkeypatch.delenv(name)


@pytest.fixture
def test_settings() -> Settings:
    """Build settings pointed at the test database.

    :returns: The settings of :func:`build_test_settings`.
    """
    return build_test_settings()


def build_test_settings() -> Settings:
    """Build settings pointed at the test database.

    The configuration file points at a path that does not exist, so the
    app lifespan never syncs a developer's ``catalog.yaml`` into the
    test database. Auth settings are pinned (whatever the developer's
    environment says): no OIDC, dev auth enabled with the test secret.
    Fixtures wider than a test (module-scoped apps) call it directly.

    :returns: A :class:`Settings` instance whose ``database_url`` is
        read from ``ADRIANO_TEST_DATABASE_URL``.
    """
    settings = Settings()
    return settings.model_copy(
        update={
            "database_url": TEST_DATABASE_URL,
            "config_file": str(Path(__file__).parent / "no-catalog.yaml"),
            "oidc_authority": None,
            "oidc_issuer": None,
            "oidc_audience": "adr_viewer",
            "oidc_roles_claim": "roles",
            "oidc_client_id": None,
            "oidc_client_secret": None,
            "dev_auth_enabled": True,
            "dev_shared_secret": TEST_DEV_SECRET,
            "session_key": SecretStr(TEST_SESSION_KEY),
            "session_idle_minutes": 480,
            "session_max_hours": 24,
        }
    )


@pytest.fixture
def client(test_settings: Settings) -> Iterator[TestClient]:
    """Build a test client wired to the test database.

    :param test_settings: Settings pointed at the test database.
    :returns: A :class:`~fastapi.testclient.TestClient` for the app.
    """
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    with https_client(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def listener() -> Iterator[psycopg.Connection]:
    """
    Listen on the poll-job channel on a connection of its own.

    :returns: The autocommit connection.
    """
    with psycopg.connect(database_url_for_tests(), autocommit=True) as conn:
        conn.execute(f"LISTEN {POLL_JOB_CHANNEL}")
        yield conn
