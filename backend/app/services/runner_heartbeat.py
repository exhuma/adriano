"""
The heartbeat of an ingest runner and the health of its loop.

The runner's main loop reports what it does to a :class:`LoopHealth`.
A daemon thread (:class:`RunnerHeartbeat`) wakes every
:data:`~app.services.runner_status.HEARTBEAT_SECONDS`; while the loop
is healthy it writes the runner row's ``heartbeat_at`` (with the
activity and the current job) and touches the liveness file
(:data:`LIVENESS_PATH`), which the orchestrator's liveness probe
checks. The loop is healthy when it made progress within
:data:`~app.services.runner_status.STALE_AFTER_SECONDS`, or when the
job it runs started less than :data:`HUNG_JOB_SECONDS` ago. A job past
that counts as hung. There is no separate job timeout.

The thread is also the runner's watchdog: when it finds the loop
unhealthy (a hung job, or a loop stuck for a minute) it withholds the
heartbeat, logs at critical level and ends the process at once with
exit code :data:`HUNG_EXIT_CODE` (``os._exit``: the main thread is
stuck and cannot unwind). PostgreSQL then releases the lease with the
dropped connections, any orchestrator restarts the runner on its exit
(a Compose restart policy does not act on an unhealthy container), and
the next leader fails the job with ``runner_lost``.

A thread of its own, rather than the loop itself, writes the heartbeat
so that a long poll is not mistaken for a dead runner; the loop's
health decides, so a hung loop is not hidden by a live thread.

Before the thread starts, while the runner waits for the database
schema or, as a standby, for the lease, it has no row of its own: its
waiting loop keeps only the liveness file fresh
(:meth:`RunnerHeartbeat.keep_alive`), on the same health rule.

The heartbeat, like the record of a stop, is a write the runner may
skip (:class:`BestEffort`): when the database cannot be used, the row
goes stale, which is what it should say.

Public API: :data:`LIVENESS_PATH`, :data:`HUNG_JOB_SECONDS`,
:data:`HUNG_EXIT_CODE`, :data:`Terminate`, :class:`BestEffort`,
:class:`LoopHealth`, :class:`HeartbeatTarget`, :class:`RunnerHeartbeat`.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.clock import MonotonicClock
from app.services.runner_status import HEARTBEAT_SECONDS, STALE_AFTER_SECONDS
from app.storage.port import CatalogStore, RunnerActivity

logger = logging.getLogger(__name__)

#: The file the heartbeat touches; the runner's liveness probe checks
#: its age.
LIVENESS_PATH = Path("/tmp/adriano-runner-alive")

#: Seconds after which a running job counts as hung.
HUNG_JOB_SECONDS = 30 * 60

#: Exit code of a runner the watchdog ended because its loop hung.
HUNG_EXIT_CODE = 1

#: Ends the process with an exit code, without unwinding the stuck
#: main thread (``os._exit``; tests inject a recorder).
type Terminate = Callable[[int], object]


class BestEffort(Protocol):
    """
    Runs a write of the runner row that may be skipped.

    Implemented by :class:`app.runner_composition.BestEffortWrites`,
    which keeps the database errors out of the services.
    """

    def __call__[T](
        self, write: Callable[[CatalogStore], T], skipped: str
    ) -> T | None:
        """
        Run *write* in a unit of work of its own.

        :param write: The write.
        :param skipped: Logged, with the error's type, when the
            database could not be used.
        :returns: What *write* returned; ``None`` if it was skipped.
        """
        ...


class LoopHealth:
    """
    What the runner's loop last did, shared with the heartbeat thread.

    :param clock: Monotonic time source.
    """

    def __init__(self, clock: MonotonicClock) -> None:
        """
        Start healthy: the loop made progress now.

        :param clock: Monotonic time source.
        """
        self._clock = clock
        self._lock = threading.Lock()
        self._progress_at = clock()
        self._job_id: uuid.UUID | None = None
        self._job_started_at = 0.0

    def progress(self) -> None:
        """Record that the loop went round."""
        with self._lock:
            self._progress_at = self._clock()

    def job_started(self, job_id: uuid.UUID) -> None:
        """
        Record that the loop started a job.

        :param job_id: The job.
        """
        with self._lock:
            self._job_id = job_id
            self._job_started_at = self._progress_at = self._clock()

    def job_finished(self) -> None:
        """Record that the loop finished its job."""
        with self._lock:
            self._job_id = None
            self._progress_at = self._clock()

    def activity(self) -> tuple[RunnerActivity, uuid.UUID | None]:
        """
        Tell what the loop is doing.

        :returns: ``polling`` and the job, or ``idle`` and ``None``.
        """
        with self._lock:
            job_id = self._job_id
        if job_id is None:
            return RunnerActivity.IDLE, None
        return RunnerActivity.POLLING, job_id

    def healthy(self) -> bool:
        """
        Tell whether the loop is healthy.

        :returns: Whether it made progress within the stale limit, or
            runs a job that started less than :data:`HUNG_JOB_SECONDS`
            ago.
        """
        now = self._clock()
        with self._lock:
            if now - self._progress_at < STALE_AFTER_SECONDS:
                return True
            running = self._job_id is not None
            return running and now - self._job_started_at < HUNG_JOB_SECONDS


@dataclass(frozen=True, slots=True)
class HeartbeatTarget:
    """
    Where a runner's heartbeat goes.

    :param namespace: The runner's namespace (its row).
    :param instance_id: The runner's process.
    :param liveness_path: The file to touch (:data:`LIVENESS_PATH` in
        production).
    """

    namespace: str
    instance_id: str
    liveness_path: Path


class RunnerHeartbeat:
    """
    Writes the heartbeat of a healthy runner from a daemon thread.

    :param write: Runs the heartbeat's write (on the storage's own
        connections, not the lease's).
    :param health: The loop's health.
    :param target: The runner row and the liveness file.
    :param terminate: Ends the process when the loop is unhealthy
        (``os._exit`` in production).
    """

    def __init__(
        self,
        write: BestEffort,
        health: LoopHealth,
        target: HeartbeatTarget,
        terminate: Terminate,
    ) -> None:
        """
        Store the collaborators; the thread starts with :meth:`start`.

        :param write: Runs the heartbeat's write.
        :param health: The loop's health.
        :param target: The runner row and the liveness file.
        :param terminate: Ends the process when the loop is unhealthy.
        """
        self._write = write
        self._health = health
        self._target = target
        self._terminate = terminate
        self._halt = threading.Event()
        self._thread: threading.Thread | None = None

    def beat(self) -> bool:
        """
        Write one heartbeat if the loop is healthy, else end the process.

        :returns: Whether the row was written and the file touched;
            ``False`` when the loop is unhealthy and *terminate*
            returned (only an injected one does).
        """
        if not self._health.healthy():
            logger.critical(
                "runner loop is stuck: heartbeat withheld, exiting with "
                "code %d so the runner is restarted",
                HUNG_EXIT_CODE,
            )
            self._terminate(HUNG_EXIT_CODE)
            return False
        activity, job_id = self._health.activity()
        target = self._target
        own = self._write(
            lambda store: store.heartbeat_runner(
                target.namespace, target.instance_id, activity, job_id
            ),
            "heartbeat not written",
        )
        if own is None:
            return False
        if not own:
            logger.warning("runner row belongs to another instance")
            return False
        return self._touch()

    def keep_alive(self) -> bool:
        """
        Touch the liveness file, and nothing else, if the loop is healthy.

        For the runner's waiting loop, before the thread starts: the
        runner has no row of its own yet.

        :returns: Whether the file was touched.
        """
        if not self._health.healthy():
            logger.warning("runner wait is stuck: liveness file not touched")
            return False
        return self._touch()

    def _touch(self) -> bool:
        """
        Touch the liveness file.

        :returns: Whether it was touched.
        """
        try:
            self._target.liveness_path.touch()
        except OSError as exc:
            logger.warning("liveness file not touched: %s", exc)
            return False
        return True

    def start(self) -> None:
        """Start the thread: one heartbeat now, then one per interval."""
        self._halt.clear()
        self._thread = threading.Thread(
            target=self._run, name="runner-heartbeat", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the thread and wait for it."""
        self._halt.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None

    def _run(self) -> None:
        """Beat until stopped."""
        while True:
            self.beat()
            if self._halt.wait(HEARTBEAT_SECONDS):
                return
