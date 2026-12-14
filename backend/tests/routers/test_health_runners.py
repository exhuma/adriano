"""
Tests for the ``runners`` field of ``GET /healthz``.

The module's catalog has three namespaces with a pollable registration
(``secret-alpha``, ``secret-beta``, ``secret-gamma``) and
``secret-delta``, whose only registration is push-only, so it needs no
runner. ``/healthz`` is public: no namespace id may appear in it.
Runner rows are written through the storage port; a stale heartbeat is
set back in the database, never waited for.
"""

from pathlib import Path
from typing import NoReturn

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from app.catalog_config import CatalogConfig
from app.config import Settings, get_settings
from app.main import create_app
from app.services import poll_jobs
from app.storage.port import CatalogStoreProvider, RunnerStart
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import https_client

CATALOG = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [r]}}]
namespaces:
  - {id: secret-alpha, title: Alpha, approval_policy: global}
  - {id: secret-beta, title: Beta, approval_policy: global}
  - {id: secret-gamma, title: Gamma, approval_policy: global}
  - {id: secret-delta, title: Delta, approval_policy: global}
sources:
  - {id: one, namespace: secret-alpha, type: filesystem, root: ./r,
     published_ref: local}
  - {id: two, namespace: secret-beta, type: filesystem, root: ./r,
     published_ref: local}
  - {id: three, namespace: secret-gamma, type: filesystem, root: ./r,
     published_ref: local}
  - {id: four, namespace: secret-delta, type: filesystem, root: ./r,
     published_ref: local, intake: [push]}
access: {read: [admin], operate: [admin]}
"""

PUSH_ONLY = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [r]}}]
namespaces: [{id: secret-delta, title: Delta, approval_policy: global}]
sources:
  - {id: four, namespace: secret-delta, type: filesystem, root: ./r,
     published_ref: local, intake: [push]}
"""

INSTANCE = "host:1:abc"
EXPECTED = ("secret-alpha", "secret-beta", "secret-gamma")


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    """
    Write the module's catalog.

    :param tmp_path: Pytest temporary directory.
    :returns: The file path.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(CATALOG, encoding="utf-8")
    return path


def start_runners(provider: PostgresStoreProvider, *namespaces: str) -> None:
    """
    Record a live runner of each namespace.

    :param provider: Store provider.
    :param namespaces: The namespaces.
    """
    with provider.unit_of_work() as store:
        for namespace in namespaces:
            store.upsert_runner(
                RunnerStart(
                    namespace=namespace,
                    instance_id=INSTANCE,
                    version="dev",
                    poll_interval_minutes=15,
                )
            )


def make_stale(engine: Engine, namespace: str) -> None:
    """
    Set a runner's heartbeat five minutes back.

    :param engine: Engine of the test database.
    :param namespace: The runner's namespace.
    """
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE ingest_runner SET heartbeat_at = "
                "now() - interval '5 minutes' WHERE namespace = :ns"
            ),
            {"ns": namespace},
        )


def stop(provider: PostgresStoreProvider, namespace: str) -> None:
    """
    Record that a namespace's runner stopped.

    :param provider: Store provider.
    :param namespace: The namespace.
    """
    with provider.unit_of_work() as store:
        store.stop_runner(namespace, INSTANCE)


def test_every_expected_namespace_live_is_ok(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure live runners of every expected namespace read ``ok``."""
    start_runners(provider, *EXPECTED)

    response = client.get("/healthz")

    assert (response.status_code, response.json()["runners"]) == (200, "ok")


def test_some_expected_namespaces_live_is_stale(
    client: TestClient, provider: PostgresStoreProvider, clean_engine: Engine
) -> None:
    """Ensure one live runner beside stale and stopped ones is ``stale``."""
    start_runners(provider, *EXPECTED)
    make_stale(clean_engine, "secret-beta")
    stop(provider, "secret-gamma")

    response = client.get("/healthz")

    assert (response.status_code, response.json()["runners"]) == (
        200,
        "stale",
    )
    assert "secret" not in response.text
    assert INSTANCE not in response.text


def test_no_expected_namespace_live_is_none(
    client: TestClient, provider: PostgresStoreProvider, clean_engine: Engine
) -> None:
    """Ensure stale or stopped runners only read ``none``."""
    start_runners(provider, "secret-alpha", "secret-beta")
    make_stale(clean_engine, "secret-alpha")
    stop(provider, "secret-beta")

    response = client.get("/healthz")

    assert (response.status_code, response.json()["runners"]) == (
        200,
        "none",
    )


def _health(settings: Settings) -> tuple[int, object]:
    """
    Ask a fresh app with *settings* for ``/healthz``.

    :param settings: Settings of the app.
    :returns: The status code and the ``runners`` field.
    """
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with https_client(app) as fresh:
        response = fresh.get("/healthz")
    return response.status_code, response.json()["runners"]


@pytest.mark.usefixtures("clean_engine")
def test_no_namespace_needing_a_runner_is_ok(
    test_settings: Settings, tmp_path: Path
) -> None:
    """Ensure a catalog of push-only registrations reads ``ok``."""
    path = tmp_path / "push-only.yaml"
    path.write_text(PUSH_ONLY, encoding="utf-8")
    settings = test_settings.model_copy(update={"config_file": str(path)})

    assert _health(settings) == (200, "ok")


@pytest.mark.usefixtures("clean_engine")
def test_unloaded_catalog_is_null(test_settings: Settings) -> None:
    """Ensure no runner state is claimed without a catalog file."""
    assert _health(test_settings) == (200, None)


def test_failed_read_is_null(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Ensure a database error reading the runners is null, not 503."""

    def failing(
        _provider: CatalogStoreProvider, _config: CatalogConfig
    ) -> NoReturn:
        raise OperationalError("SELECT", {}, Exception("gone"))

    monkeypatch.setattr(poll_jobs, "runners_health", failing)

    response = client.get("/healthz")

    assert (response.status_code, response.json()["runners"]) == (200, None)
    assert "runners not read: database error OperationalError" in caplog.text
