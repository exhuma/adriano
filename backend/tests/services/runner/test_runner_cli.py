"""
Tests for ``adriano runner`` and for ``adriano poll`` beside a runner.

The runner command runs in the test's main thread, where it installs
its signal handlers; an operator thread waits (on a deadline) until the
runner has finished its start-up poll, then sends SIGTERM or kills the
lease connection. A no-op SIGTERM handler is installed around those
tests, so a signal that arrives outside the runner's handler never
stops the test run.
"""

import io
import os
import signal
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine

from app.cli import main
from app.cli import runner as runner_cli
from app.config import Settings
from app.storage.port import PollJobState, PollTrigger, RunnerActivity
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import jobs
from tests.services.test_wiring import EXAMPLE, POLICY_ONLY, with_config
from tests.storage.conftest import database_url_for_tests
from tests.storage.test_runner_lease import terminate
from tests.support.jobs import DEADLINE_SECONDS, NOWHERE_URL, read_runners


@pytest.fixture
def settings(tmp_path: Path, test_settings: Settings) -> Settings:
    """
    Point the test settings at a catalog with namespace ``test``.

    ``test`` has no registration, so every poll is quick and opens
    nothing.

    :param tmp_path: Temporary directory.
    :param test_settings: Test settings.
    :returns: The settings.
    """
    path = tmp_path / "catalog.yaml"
    catalog = POLICY_ONLY.replace(
        "{id: ns, title: Namespace", "{id: test, title: Test"
    )
    path.write_text(catalog, encoding="utf-8")
    return with_config(test_settings, path)


@pytest.fixture
def alive(tmp_path: Path) -> Path:
    """
    Place the runner's liveness file in the test's directory.

    :param tmp_path: Temporary directory.
    :returns: The liveness file, not yet created.
    """
    return tmp_path / "alive"


@pytest.fixture
def harmless_sigterm() -> Iterator[None]:
    """Ignore SIGTERM outside the runner's own handler."""
    previous = signal.signal(signal.SIGTERM, lambda *_: None)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous)


def sigterm() -> None:
    """Send SIGTERM to this process."""
    os.kill(os.getpid(), signal.SIGTERM)


def first_poll_done(provider: PostgresStoreProvider) -> bool:
    """
    Tell whether the runner has finished its start-up poll.

    :param provider: Store provider.
    :returns: Whether a job of namespace ``test`` is ``done``.
    """
    return any(job.state is PollJobState.DONE for job in jobs(provider))


def once_started(
    provider: PostgresStoreProvider, action: Callable[[], None]
) -> tuple[threading.Thread, list[bool]]:
    """
    Run *action* in a thread once the runner has polled at start.

    If the runner does not get there within the deadline, the thread
    sends SIGTERM instead, so the command returns and the test fails.

    :param provider: Store provider.
    :param action: What the operator does to the running runner.
    :returns: The thread and a list that receives whether it started.
    """
    started: list[bool] = []

    def operate() -> None:
        deadline = time.monotonic() + DEADLINE_SECONDS
        while not first_poll_done(provider) and time.monotonic() < deadline:
            time.sleep(0.05)
        started.append(first_poll_done(provider))
        (action if started[0] else sigterm)()

    thread = threading.Thread(target=operate, name="operator")
    thread.start()
    return thread, started


@pytest.mark.usefixtures("harmless_sigterm")
def test_runner_command_stops_cleanly_on_sigterm(
    settings: Settings, provider: PostgresStoreProvider, alive: Path
) -> None:
    """Ensure SIGTERM ends the runner with 0, recorded and unlocked."""
    operator, started = once_started(provider, sigterm)

    code = runner_cli.runner(settings, "test", alive)
    operator.join(DEADLINE_SECONDS)

    assert (started, code) == ([True], 0)
    row = read_runners(provider)["test"]
    assert row.stopped_at is not None
    assert row.activity is RunnerActivity.IDLE
    (startup,) = jobs(provider)
    assert (startup.trigger, startup.state) == (
        PollTrigger.SCHEDULE,
        PollJobState.DONE,
    )
    with RunnerLease(database_url_for_tests(), "test") as lease:
        assert lease.try_acquire() is True


@pytest.mark.usefixtures("harmless_sigterm")
def test_runner_command_exits_1_when_the_lease_is_lost(
    settings: Settings,
    provider: PostgresStoreProvider,
    engine: Engine,
    alive: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure a killed lease connection ends the runner with 1."""
    lease = RunnerLease(database_url_for_tests(), "test")
    operator, started = once_started(provider, lambda: terminate(engine, lease))

    code = runner_cli.runner(settings, "test", alive)
    operator.join(DEADLINE_SECONDS)

    assert (started, code) == ([True], 1)
    assert (
        "lost the runner lease of namespace 'test'" in capsys.readouterr().err
    )


def test_runner_command_exits_1_on_a_database_error(
    settings: Settings,
    alive: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure an unreachable database ends the runner with 1."""
    nowhere = settings.model_copy(update={"database_url": NOWHERE_URL})

    code = runner_cli.runner(nowhere, "test", alive)

    assert code == 1
    assert "database unavailable" in capsys.readouterr().err
    assert not alive.exists()


def test_runner_command_refuses_an_unknown_namespace(
    test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure a namespace that is not configured exits 2."""
    settings = with_config(test_settings, EXAMPLE)

    code = main(["runner", "--namespace", "nowhere"], settings=settings)

    assert code == 2
    assert "namespace 'nowhere' is not configured" in capsys.readouterr().err


def test_runner_command_refuses_a_catalog_that_did_not_load(
    tmp_path: Path, test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure a missing catalog file exits 2 before any database work."""
    settings = with_config(test_settings, tmp_path / "missing.yaml")

    code = main(["runner", "--namespace", "test"], settings=settings)

    assert code == 2
    assert "the catalog file did not load" in capsys.readouterr().err


def test_runner_command_needs_a_namespace(test_settings: Settings) -> None:
    """Ensure runner without --namespace is a usage error (exit 2)."""
    with pytest.raises(SystemExit) as exited:
        main(["runner"], settings=test_settings, out=io.StringIO())

    assert exited.value.code == 2


def test_poll_command_refuses_while_a_runner_holds_the_lease(
    settings: Settings,
    provider: PostgresStoreProvider,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure poll leaves a running runner's namespace alone, with a hint."""
    with RunnerLease(database_url_for_tests(), "test") as runner_lease:
        assert runner_lease.try_acquire()

        code = main(["poll", "--namespace", "test"], settings=settings)

    error = capsys.readouterr().err
    assert code == 2
    assert "Poll now" in error
    assert "POST /api/v1/ns/test/sources/jobs" in error
    assert jobs(provider) == []


def test_poll_command_runs_a_cli_job_and_frees_the_lease(
    settings: Settings, provider: PostgresStoreProvider
) -> None:
    """Ensure poll runs one ``cli`` job and lets a runner start after."""
    out = io.StringIO()

    code = main(["poll", "--namespace", "test"], settings=settings, out=out)

    assert code == 0
    assert "nothing to poll" in out.getvalue()
    (job,) = jobs(provider)
    assert (job.trigger, job.state) == (PollTrigger.CLI, PollJobState.DONE)
    with RunnerLease(database_url_for_tests(), "test") as lease:
        assert lease.try_acquire() is True
