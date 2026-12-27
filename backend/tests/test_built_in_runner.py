"""
Test of the runner that comes with Adriano: the real program and a folder.

It is the only test that starts processes and a web server: everything
else about syncs is tested over HTTP (``tests/routers/test_sync.py``).
"""

import datetime
import socket
import threading
import time
import tomllib
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from purveyor.sources.models import Source
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.errors import ConfigurationError
from app.main import create_app
from app.spaces import runners
from tests.routers.conftest import adr, clean_engine  # noqa: F401
from tests.storage.conftest import migrated_engine  # noqa: F401
from tests.support.catalog import SourceSpec, SpaceSpec

ONE = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000001")
TWO = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000002")


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name the space of the test: public, with a folder.

    :returns: The space.
    """
    folder = SourceSpec(
        name="files", adapter="folder", settings={"folder": "adrs", "path": ""}
    )
    return (
        SpaceSpec(
            slug="test",
            sources=(folder,),
            visibility="public",
            approval_required=False,
        ),
    )


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """
    Create the folder of the source.

    :param tmp_path: Temporary directory.
    :returns: The folder.
    """
    folder = tmp_path / "adrs"
    folder.mkdir()
    (folder / "2024-01-01-a.md").write_bytes(adr(ONE))
    (folder / "README.md").write_text("not an ADR", encoding="utf-8")
    return folder


def _wait(condition: Callable[[], bool]) -> None:
    """
    Wait until something is true.

    :param condition: Tells whether it is.
    """
    deadline = time.monotonic() + 30
    while not condition():
        assert time.monotonic() < deadline, "nothing happened in 30 seconds"
        time.sleep(0.1)


@pytest.fixture
def server(
    test_settings: Settings,
    clean_engine: Engine,  # noqa: F811
    folder: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[str]:
    """
    Serve the application with its built-in runner on a free port.

    :param test_settings: Base test settings.
    :param clean_engine: The database with the space of the test.
    :param folder: The folder of the source.
    :param tmp_path: Temporary directory.
    :param monkeypatch: Sets the port.
    :returns: The base URL.
    """
    config = tmp_path / "runner.toml"
    config.write_text(
        f'[folders.adrs]\npath = "{folder}"\nspaces = ["test"]\n',
        encoding="utf-8",
    )
    settings = test_settings.model_copy(
        update={
            "built_in_runner": True,
            "runner_config": config,
        }
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    monkeypatch.setattr(runners, "SERVE_PORT", port)
    web = uvicorn.Server(
        uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=1)
    )
    thread = threading.Thread(target=web.run, args=([listener],))
    thread.start()
    yield f"http://127.0.0.1:{port}"
    web.should_exit = True
    thread.join(20)
    assert not thread.is_alive(), "the application did not stop"


def test_the_built_in_runner_keeps_the_records_up_to_date(
    server: str,
    folder: Path,
    clean_engine: Engine,  # noqa: F811
) -> None:
    """Ensure the runner program reads a folder, and follows its changes."""

    def titles() -> list[str]:
        found = httpx.get(f"{server}/api/v1/records").json()["items"]
        return sorted(item["title"] for item in found)

    _wait(lambda: titles() == ["A decision"])
    (folder / "2024-01-01-a.md").unlink()
    (folder / "2024-01-02-b.md").write_bytes(adr(TWO, title="Another"))
    now = datetime.datetime.now(datetime.UTC)
    with Session(clean_engine) as session, session.begin():
        session.execute(update(Source).values(next_sync_at=now))

    _wait(lambda: titles() == ["Another"])


def test_a_wrong_runner_configuration_stops_the_start(
    test_settings: Settings, tmp_path: Path
) -> None:
    """Ensure a mistake in the runner's file is reported at the start."""
    config = tmp_path / "runner.toml"
    config.write_text("[folder.typo]", encoding="utf-8")
    settings = test_settings.model_copy(
        update={"built_in_runner": True, "runner_config": config}
    )

    with (
        pytest.raises(ConfigurationError, match="ADRIANO_RUNNER_CONFIG"),
        TestClient(create_app(settings)),
    ):
        pass


def test_the_runner_gets_the_extra_certificates(
    test_settings: Settings, tmp_path: Path
) -> None:
    """Ensure own certificates reach the runner with its other settings."""
    config = tmp_path / "runner.toml"
    config.write_text('[folders.adrs]\npath = "/adrs"\n', encoding="utf-8")
    certificates = tmp_path / "certs"
    certificates.mkdir()
    (certificates / "a.crt").write_text("CERT A", encoding="utf-8")
    (certificates / "notes.txt").write_text("no certificate")
    single = tmp_path / "b.pem"
    single.write_text("CERT B", encoding="utf-8")
    settings = test_settings.model_copy(
        update={
            "runner_config": config,
            "extra_ca_certs": (certificates, single),
        }
    )

    with runners.runner_configuration(settings) as written:
        assert written is not None
        content = tomllib.loads(written.read_text(encoding="utf-8"))
        bundle = Path(content["ca_file"]).read_text(encoding="utf-8")

    assert content["folders"] == {"adrs": {"path": "/adrs"}}
    assert bundle == "CERT A\nCERT B"
    assert not written.exists()
