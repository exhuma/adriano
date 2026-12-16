"""
Tests for a runner that waits for the database schema or the lease.

Before the heartbeat thread starts, the waiting loop keeps the liveness
file fresh itself and writes no runner row. The clock is fake; a fake
stop event returns from the pauses at once.
"""

import threading
from pathlib import Path

from app.services.runner_status import HEARTBEAT_SECONDS, STALE_AFTER_SECONDS
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import Build, WaitSpy
from tests.storage.conftest import database_url_for_tests
from tests.support.jobs import FakeClock, read_runners


class InstantStop(threading.Event):
    """
    A stop event whose waits return at once and note the liveness file.

    It sets itself on the third wait.

    :param alive: The liveness file.
    """

    def __init__(self, alive: Path) -> None:
        """
        Start unset.

        :param alive: The liveness file.
        """
        super().__init__()
        self.alive = alive
        self.pauses: list[tuple[float | None, bool]] = []

    def wait(self, timeout: float | None = None) -> bool:
        """
        Note the pause and whether the file was fresh, then clear it.

        :param timeout: The pause asked for.
        :returns: Whether the event is set.
        """
        self.pauses.append((timeout, self.alive.exists()))
        self.alive.unlink(missing_ok=True)
        if len(self.pauses) == 3:
            self.set()
        return self.is_set()


def test_schema_wait_keeps_the_liveness_file_fresh(
    build: Build, provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure every schema check finds the file touched and no row."""
    alive = tmp_path / "alive"
    answers = iter([False, False, True])
    seen: list[tuple[bool, int]] = []

    def ready() -> bool:
        seen.append((alive.exists(), len(read_runners(provider))))
        alive.unlink(missing_ok=True)
        return next(answers)

    build(schema_ready=ready).start()

    assert seen == [(True, 0), (True, 0), (True, 0)]


def test_long_pause_touches_the_file_every_heartbeat(
    build: Build, tmp_path: Path
) -> None:
    """Ensure a pause longer than a heartbeat is cut and touched within."""
    stop = InstantStop(tmp_path / "alive")
    pause = 2 * HEARTBEAT_SECONDS + 5

    build(schema_ready=lambda: False, schema_retry_seconds=pause).run(stop)

    assert stop.pauses == [
        (HEARTBEAT_SECONDS, True),
        (HEARTBEAT_SECONDS, True),
        (5, True),
    ]


def test_stalled_wait_lets_the_liveness_file_go_stale(
    build: Build, clock: FakeClock, tmp_path: Path
) -> None:
    """Ensure a check that took a minute leaves the file untouched once."""
    alive = tmp_path / "alive"
    seen: list[bool] = []

    def ready() -> bool:
        seen.append(alive.exists())
        alive.unlink(missing_ok=True)
        if len(seen) == 1:
            clock.advance(STALE_AFTER_SECONDS)
        return len(seen) == 3

    build(schema_ready=ready).start()

    assert seen == [True, False, True]


def test_standby_waits_for_the_lease_and_keeps_its_file_fresh(
    build: Build, provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a standby touches its own file and leaves the leader's row."""
    leader = build()
    assert leader.start()
    alive = tmp_path / "standby-alive"
    seen: list[tuple[bool, bool, str]] = []
    with RunnerLease(database_url_for_tests(), "test") as lease:

        class Standby(WaitSpy):
            def try_acquire(self) -> bool:
                fresh = alive.exists()
                alive.unlink(missing_ok=True)
                owner = read_runners(provider)["test"].instance_id
                acquired = super().try_acquire()
                seen.append((acquired, fresh, owner))
                if not acquired and len(seen) == 2:
                    leader.close()
                return acquired

        standby = build(
            lease=Standby(lease), instance_id="standby", liveness_path=alive
        )

        started = standby.start()

    assert started is True
    assert seen == [
        (False, True, "runner-test"),
        (False, True, "runner-test"),
        (True, True, "runner-test"),
    ]
