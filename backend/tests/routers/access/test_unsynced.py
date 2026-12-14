"""
Polls and pushes while the source registrations are not synced.

The ``client`` fixture stores ``remote`` in B. A new catalog moves it
to A, whose operator is ``operator-a``. When the startup sync works,
``remote`` keeps B and is disabled
(:func:`app.services.registrations.effective_config`): operator-a
cannot poll it and its push token is void. When the sync fails, nothing
reconciled the moved catalog with the database, so polls and pushes
answer 503 ``registrations_not_synced`` instead of acting on ``remote``
as if it were in A, until a retry of the sync succeeds. A catalog file
that could not be loaded (sync skipped) is refused the same way, and
never retried.

The retry tests inject the clock of
:class:`~app.composition.CatalogState`; those without a database
replace the sync with :class:`FakeSync`, which records its attempts.
"""

import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

from app import composition
from app.catalog_config import CatalogConfig, ConfigFileStatus
from app.composition import (
    SYNC_RETRY_SECONDS,
    CatalogRuntime,
    CatalogState,
    SyncStatus,
)
from app.config import Settings, get_settings
from app.domain.visibility import Visibility
from app.errors import RegistrationsNotSyncedError
from app.main import create_app
from app.services.registrations import sync_registrations
from app.storage.port import CatalogStoreProvider
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import https_client, sign_in
from tests.routers.access.support import B
from tests.routers.approval.support import candidate, push

REMOTE_TOKEN = "push-remote-" + "d4" * 16
NEW = uuid.UUID("d4d4d4d4-0000-4000-8000-000000000001")
POLLS = ["/api/v1/sources/remote/poll", "/api/v1/sources/poll"]
RETRY_HINT = (
    "Adriano retries the sync on the next poll or push once the database "
    "is reachable (at most every 30 seconds)"
)

#: Configurations of the tests without a database.
LOADED = CatalogConfig(path="catalog.yaml", file_status=ConfigFileStatus.OK)
EFFECTIVE = CatalogConfig(path="effective", file_status=ConfigFileStatus.OK)
UNLOADED = CatalogConfig(
    path="catalog.yaml", file_status=ConfigFileStatus.MISSING
)
#: Never used: :class:`FakeSync` stands in for the database.
NO_DATABASE = cast(CatalogStoreProvider, object())


class Clock:
    """A settable monotonic time source, starting at 0 seconds."""

    def __init__(self) -> None:
        """Start at 0."""
        self.now = 0.0

    def __call__(self) -> float:
        """
        Read the time.

        :returns: The current fake time.
        """
        return self.now


class FakeSync:
    """
    Stand-in for ``sync_registrations`` that records when it ran.

    :param clock: The clock of the state under test.
    :param result: The effective configuration, or ``None`` for a
        database that is down.
    :param during: Called while the sync runs.
    """

    def __init__(
        self,
        clock: Clock,
        result: CatalogConfig | None = None,
        during: Callable[[], None] | None = None,
    ) -> None:
        """
        Record nothing yet.

        :param clock: The clock of the state under test.
        :param result: The effective configuration, or ``None``.
        :param during: Called while the sync runs.
        """
        self.clock = clock
        self.result = result
        self.during = during
        self.attempts: list[float] = []

    def __call__(
        self, provider: CatalogStoreProvider, config: CatalogConfig
    ) -> CatalogConfig | None:
        """
        Record an attempt, then fail or return :attr:`result`.

        :param provider: Ignored.
        :param config: Ignored.
        :returns: :attr:`result`.
        :raises OperationalError: If :attr:`result` is ``None``.
        """
        self.attempts.append(self.clock())
        if self.during is not None:
            self.during()
        if self.result is None:
            _database_down()
        return self.result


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

    assert _refusal(response) == (503, "registrations_not_synced", RETRY_HINT)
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


def _inject_clock(test_client: TestClient, clock: Clock) -> None:
    """
    Give the running instance a catalog state that reads *clock*.

    :param test_client: Client of the instance; its startup ran.
    :param clock: The clock, as at startup.
    """
    app = cast(FastAPI, test_client.app)
    app.state.catalog = CatalogState(app.state.catalog.runtime, clock)


def test_poll_goes_through_once_a_retry_syncs(
    unsynced: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure a due retry syncs, keeps ``remote`` in B and shows healthy."""
    clock = Clock()
    _inject_clock(unsynced, clock)
    monkeypatch.setattr(composition, "sync_registrations", sync_registrations)
    clock.now = SYNC_RETRY_SECONDS

    poll = unsynced.post("/api/v1/sources/poll")
    health = unsynced.get("/healthz").json()

    assert (poll.status_code, poll.json()["accepted"]) == (
        202,
        ["central", "pollonly"],
    )
    assert health["registrations"] == "synced"


def _refused(state: CatalogState, clock: Clock, now: float) -> str:
    """
    Ask *state* for the intake configuration at *now*; expect a refusal.

    :param state: The state under test.
    :param clock: Its clock.
    :param now: The time of the call.
    :returns: The hint of the refusal.
    """
    clock.now = now
    with pytest.raises(RegistrationsNotSyncedError) as refused:
        state.intake_config(NO_DATABASE)
    return str(refused.value.hint)


def test_retry_waits_30_seconds_after_each_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure calls inside the window answer 503 without a sync."""
    clock = Clock()
    sync = FakeSync(clock)
    monkeypatch.setattr(composition, "sync_registrations", sync)
    state = CatalogState(CatalogRuntime(LOADED, SyncStatus.FAILED), clock)

    for now in (29.9, 30.0, 59.9):
        _refused(state, clock, now)

    assert sync.attempts == [30.0]


def test_successful_retry_replaces_the_runtime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure later requests get the effective configuration."""
    clock = Clock()
    monkeypatch.setattr(
        composition, "sync_registrations", FakeSync(clock, EFFECTIVE)
    )
    state = CatalogState(CatalogRuntime(LOADED, SyncStatus.FAILED), clock)
    clock.now = SYNC_RETRY_SECONDS

    config = state.intake_config(NO_DATABASE)

    assert (config, state.runtime) == (
        EFFECTIVE,
        CatalogRuntime(EFFECTIVE, SyncStatus.SYNCED),
    )


def test_skipped_sync_is_never_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure an unloaded catalog file waits for a restart."""
    clock = Clock()
    sync = FakeSync(clock, EFFECTIVE)
    monkeypatch.setattr(composition, "sync_registrations", sync)
    state = CatalogState(CatalogRuntime(UNLOADED, SyncStatus.SKIPPED), clock)

    hint = _refused(state, clock, 3600.0)

    assert (hint, sync.attempts) == (
        "fix the catalog file (adriano check-config) and restart Adriano",
        [],
    )


def test_request_does_not_wait_for_a_running_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure a second request answers 503 while the first one retries."""
    clock = Clock()
    started, finish = threading.Event(), threading.Event()

    def hold() -> None:
        """Keep the retry running until the second request is done."""
        started.set()
        finish.wait(timeout=10)

    sync = FakeSync(clock, EFFECTIVE, during=hold)
    monkeypatch.setattr(composition, "sync_registrations", sync)
    state = CatalogState(CatalogRuntime(LOADED, SyncStatus.FAILED), clock)
    clock.now = SYNC_RETRY_SECONDS
    first = threading.Thread(target=state.intake_config, args=(NO_DATABASE,))
    first.start()
    started.wait(timeout=10)

    hint = _refused(state, clock, SYNC_RETRY_SECONDS)
    finish.set()
    first.join()

    assert (hint, sync.attempts) == (RETRY_HINT, [SYNC_RETRY_SECONDS])
