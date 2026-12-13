"""
Polls and pushes while the source registrations are not synced.

The ``client`` fixture stores ``remote`` in B. A new catalog moves it
to A, whose operator is ``operator-a``. When the startup sync works,
``remote`` keeps B and is disabled
(:func:`app.services.registrations.effective_config`): operator-a
cannot poll it and its push token is void. When the sync fails, nothing
reconciled the moved catalog with the database, so polls and pushes
answer 503 ``registrations_not_synced`` instead of acting on ``remote``
as if it were in A. A catalog file that could not be loaded (sync
skipped) is refused the same way.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from app import composition
from app.config import Settings, get_settings
from app.domain.visibility import Visibility
from app.main import create_app
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import https_client, sign_in
from tests.routers.access.support import B
from tests.routers.approval.support import candidate, push

REMOTE_TOKEN = "push-remote-" + "d4" * 16
NEW = uuid.UUID("d4d4d4d4-0000-4000-8000-000000000001")
POLLS = ["/api/v1/sources/remote/poll", "/api/v1/sources/poll"]


def _database_down(*_args: object, **_kwargs: object) -> None:
    """
    Fail like a sync against an unreachable database.

    :raises OperationalError: Always.
    """
    raise OperationalError("SELECT 1", None, Exception("database is down"))


@pytest.fixture
def moved(
    client: TestClient,
    catalog_file: Path,
    router_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> Settings:
    """
    Build settings whose catalog moves ``remote`` from B to A.

    :param client: Test client; its lifespan stored ``remote`` in B.
    :param catalog_file: The catalog of namespaces A and B.
    :param router_settings: Settings reading that catalog.
    :param monkeypatch: Pytest monkeypatch (``remote``'s push token).
    :returns: Settings reading the moved catalog.
    """
    monkeypatch.setenv("ADRIANO_PUSH_TOKEN_REMOTE", REMOTE_TOKEN)
    text = catalog_file.read_text(encoding="utf-8")
    moved_text = text.replace(
        "  - id: remote\n    namespace: second\n",
        "  - id: remote\n    namespace: test\n",
    )
    assert moved_text != text
    path = catalog_file.with_name("moved.yaml")
    path.write_text(moved_text, encoding="utf-8")
    return router_settings.model_copy(update={"config_file": str(path)})


@contextmanager
def _started(settings: Settings) -> Iterator[TestClient]:
    """
    Start Adriano with *settings*, signed in as the operator of A.

    :param settings: Settings of the new instance.
    :returns: The client, while the instance runs.
    """
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with https_client(app) as test_client:
        sign_in(test_client, sub="operator", roles=["operator-a"])
        yield test_client


@pytest.fixture
def unsynced(
    moved: Settings, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """
    Start Adriano on the moved catalog with the database down at startup.

    :param moved: Settings reading the moved catalog.
    :param monkeypatch: Pytest monkeypatch (breaks the sync).
    :returns: The client, as ``operator-a``.
    """
    monkeypatch.setattr(composition, "sync_registrations", _database_down)
    with _started(moved) as test_client:
        yield test_client


@pytest.fixture
def synced(moved: Settings) -> Iterator[TestClient]:
    """
    Start Adriano on the moved catalog with a working sync.

    :param moved: Settings reading the moved catalog.
    :returns: The client, as ``operator-a``.
    """
    with _started(moved) as test_client:
        yield test_client


def _refusal(response: Response) -> tuple[int, str, str]:
    """
    Summarise a refusal.

    :param response: The response.
    :returns: Status code, error code and hint.
    """
    body = response.json()
    return response.status_code, body["code"], body["hint"]


@pytest.mark.parametrize("path", POLLS, ids=["one", "all"])
def test_polls_are_refused_while_not_synced(
    unsynced: TestClient, provider: PostgresStoreProvider, path: str
) -> None:
    """Ensure no poll runs on the registrations of the raw catalog."""
    response = unsynced.post(path)

    assert _refusal(response) == (
        503,
        "registrations_not_synced",
        "restart Adriano once the database is reachable",
    )
    with provider.unit_of_work() as store:
        remote = store.get_registration(
            "remote", visibility=Visibility.internal([B])
        )
    assert remote is not None
    assert remote.last_attempt_at is None


def test_push_is_refused_while_not_synced(unsynced: TestClient) -> None:
    """Ensure a push token of the raw catalog is not used."""
    response = push(
        unsynced, candidate(NEW, source_id="remote"), token=REMOTE_TOKEN
    )

    assert _refusal(response)[:2] == (503, "registrations_not_synced")


def test_synced_registration_keeps_its_namespace(synced: TestClient) -> None:
    """Ensure a working sync still hides the moved registration from A."""
    poll = synced.post("/api/v1/sources/remote/poll")
    pushed = push(
        synced, candidate(NEW, source_id="remote"), token=REMOTE_TOKEN
    )

    assert (poll.status_code, pushed.status_code) == (404, 401)


def test_push_is_refused_when_the_catalog_was_not_loaded(
    router_settings: Settings, clean_engine: Engine, tmp_path: Path
) -> None:
    """Ensure a skipped sync refuses pushes and names the catalog file."""
    missing = tmp_path / "missing.yaml"
    settings = router_settings.model_copy(update={"config_file": str(missing)})

    with _started(settings) as started:
        response = push(started, candidate(NEW), token=REMOTE_TOKEN)

    assert _refusal(response) == (
        503,
        "registrations_not_synced",
        "fix the catalog file (adriano check-config) and restart Adriano",
    )
