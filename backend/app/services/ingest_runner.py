"""
The ingest runner of one namespace (``adriano runner --namespace ID``).

One long-running process per namespace polls that namespace's
registrations and holds only its secrets. It is the leader of its
namespace while it holds the namespace's lease (:class:`Lease`): a
session lock on a database connection of its own, which also listens
for the NOTIFY of new poll jobs. A second runner of the namespace waits
as a standby until the lease is free.

:meth:`IngestRunner.start`

1. waits until the database schema is at head (checking every
   :data:`SCHEMA_RETRY_SECONDS`);
2. takes the lease, retrying every :data:`STANDBY_RETRY_SECONDS`
   (while it waits in these two steps, the waiting loop touches the
   liveness file at least every
   :data:`~app.services.runner_status.HEARTBEAT_SECONDS`, but writes
   no runner row);
3. syncs the namespace's registrations
   (:func:`~app.services.registrations.sync_namespace`) and logs what
   the sync found;
4. fails the namespace's ``running`` jobs with :data:`RUNNER_LOST` (a
   previous runner died while running them) and records itself in the
   runner row;
5. listens, before the first claim, so no wake-up is lost;
6. enqueues a ``schedule`` job for the whole namespace, so a
   configuration change (which restarts the runner) takes effect at
   once;
7. starts the heartbeat thread (:mod:`app.services.runner_heartbeat`).

Each :meth:`IngestRunner.step` enqueues a ``schedule`` job when one is
due, prunes old jobs (at most every :data:`PRUNE_EVERY_SECONDS`, keeping
:data:`RETENTION`), then claims the oldest pending job (``FOR UPDATE
SKIP LOCKED``) and runs it (:mod:`app.services.ingest_jobs`). Without
a job it waits for a NOTIFY carrying its namespace, at most the given
time, in one-second slices between which it checks the stop event and
the lease.

**Schedule.** The next scheduled poll is due the poll interval after
the last whole-namespace job finished (by the database clock for the
runner row's ``next_poll_at``; the runner itself counts the interval on
its monotonic clock from that finish). An interval of ``0`` means on
request only (plus the startup job).

:meth:`IngestRunner.run` starts, steps until the stop event is set
(the CLI sets it on SIGTERM), lets the current job finish, then
:meth:`IngestRunner.close` stops the heartbeat, records the stop and
releases the lease. A lost lease connection raises
:class:`~app.errors.LeaseLostError`.

Public API: :data:`FALLBACK_SECONDS`, :data:`SCHEMA_RETRY_SECONDS`,
:data:`STANDBY_RETRY_SECONDS`, :data:`PRUNE_EVERY_SECONDS`,
:data:`RETENTION`, :data:`RUNNER_LOST`, :class:`Lease`,
:class:`RunnerParts`, :class:`RunnerOptions`, :class:`IngestRunner`.
"""

import datetime
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.catalog_config import CatalogConfig, log_config_problems
from app.services.ingest_jobs import JobContext, claim_next, run_job
from app.services.polling import PollingService
from app.services.registrations import IngestScope, sync_namespace
from app.services.runner_heartbeat import (
    LIVENESS_PATH,
    BestEffort,
    HeartbeatTarget,
    LoopHealth,
    RunnerHeartbeat,
)
from app.services.runner_status import HEARTBEAT_SECONDS
from app.storage.port import (
    CatalogStoreProvider,
    JobError,
    PollJob,
    PollJobRequest,
    PollTrigger,
    RunnerStart,
)

logger = logging.getLogger(__name__)

#: Longest wait for a NOTIFY before the runner looks for work anyway.
FALLBACK_SECONDS = 30.0
#: Seconds between two checks of the database schema at startup.
SCHEMA_RETRY_SECONDS = 5.0
#: Seconds between two attempts of a standby to take the lease.
STANDBY_RETRY_SECONDS = 30.0
#: Seconds between two prunes of old jobs.
PRUNE_EVERY_SECONDS = 3600.0
#: How long finished jobs are kept.
RETENTION = datetime.timedelta(days=7)
#: Error code of jobs whose runner was lost while running them.
RUNNER_LOST = "runner_lost"

_LOST = JobError(RUNNER_LOST, "the runner stopped while running the job")

#: Longest wait on the lease between two checks of the stop event.
_SLICE_SECONDS = 1.0

#: Monotonic time in seconds (:func:`time.monotonic`).
type Clock = Callable[[], float]


class Lease(Protocol):
    """
    The leader lease of a namespace, with its NOTIFY listener.

    Implemented by :class:`app.storage.postgres.runner_lease.RunnerLease`.
    """

    def try_acquire(self) -> bool:
        """
        Take the lease if it is free.

        :returns: Whether this process holds it.
        """
        ...

    def listen(self) -> None:
        """Listen for new poll jobs."""
        ...

    def wait(self, seconds: float) -> bool:
        """
        Wait for a new poll job of the namespace.

        :param seconds: Longest wait.
        :returns: Whether one was announced.
        :raises LeaseLostError: If the lease connection is lost.
        """
        ...

    def check(self) -> None:
        """
        Make sure the lease is still held.

        :raises LeaseLostError: If it is not.
        """
        ...

    def release(self) -> None:
        """Release the lease and stop listening."""
        ...


@dataclass(frozen=True, slots=True)
class RunnerParts:
    """
    The collaborators of a runner.

    :param provider: Storage provider.
    :param config: The runner's configuration (with adapter openers).
    :param lease: The namespace's lease, open.
    :param schema_ready: Whether the database schema is at head.
    :param polling: Builds the namespace's polling service.
    :param best_effort: Runs the writes that may be skipped when the
        database cannot be used: the heartbeat and the record of the
        stop.
    :param clock: Monotonic time source (tests inject one).
    """

    provider: CatalogStoreProvider
    config: CatalogConfig
    lease: Lease
    schema_ready: Callable[[], bool]
    polling: Callable[[IngestScope], PollingService]
    best_effort: BestEffort
    clock: Clock = field(default=time.monotonic)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunnerOptions:
    """
    How a runner identifies itself and paces its work.

    :param namespace: The runner's namespace.
    :param instance_id: Its process (host, pid and a random suffix).
    :param version: Application version.
    :param poll_interval_minutes: Minutes between scheduled polls;
        ``0`` polls on request only.
    :param fallback_seconds: Longest wait for a NOTIFY in :meth:`run`.
    :param schema_retry_seconds: Pause between schema checks.
    :param standby_retry_seconds: Pause between lease attempts.
    :param liveness_path: The file the heartbeat touches.
    """

    namespace: str
    instance_id: str
    version: str
    poll_interval_minutes: int
    fallback_seconds: float = FALLBACK_SECONDS
    schema_retry_seconds: float = SCHEMA_RETRY_SECONDS
    standby_retry_seconds: float = STANDBY_RETRY_SECONDS
    liveness_path: Path = LIVENESS_PATH


class IngestRunner:
    """
    Runs the poll jobs of one namespace while holding its lease.

    :param parts: The collaborators.
    :param options: Identity and pacing.
    """

    def __init__(self, parts: RunnerParts, options: RunnerOptions) -> None:
        """
        Prepare the runner; nothing happens before :meth:`start`.

        :param parts: The collaborators.
        :param options: Identity and pacing.
        """
        self._parts = parts
        self._options = options
        self._stop = threading.Event()
        self._health = LoopHealth(parts.clock)
        self._heartbeat = RunnerHeartbeat(
            parts.best_effort,
            self._health,
            HeartbeatTarget(
                options.namespace, options.instance_id, options.liveness_path
            ),
        )
        self._context: JobContext | None = None
        self._next_poll: float | None = None
        self._next_prune = 0.0

    def start(self) -> bool:
        """
        Become the namespace's leader and get ready to run jobs.

        :returns: ``True`` once started, ``False`` if the stop event
            was set while waiting for the schema or the lease.
        """
        options = self._options
        if not self._wait_for(
            self._parts.schema_ready,
            options.schema_retry_seconds,
            "waiting for the database schema to reach head",
        ):
            return False
        if not self._wait_for(
            self._parts.lease.try_acquire,
            options.standby_retry_seconds,
            "standby: another runner holds the lease of this namespace",
        ):
            return False
        self._context = self._job_context()
        self._recover()
        self._parts.lease.listen()
        self._enqueue_schedule()
        self._next_prune = self._parts.clock()
        self._health.progress()
        self._heartbeat.start()
        logger.info(
            "runner of namespace %s started (%s)",
            options.namespace,
            options.instance_id,
        )
        return True

    def step(self, max_wait: float) -> PollJob | None:
        """
        Do the next piece of work, or wait for some.

        :param max_wait: Longest wait for a NOTIFY when there is no
            job; ``0`` only looks.
        :returns: The job run in this step, if any.
        :raises LeaseLostError: If the lease connection is lost.
        """
        context = self._started()
        self._parts.lease.check()
        self._schedule_if_due()
        self._prune_if_due()
        job = claim_next(context)
        if job is None:
            self._idle(max_wait)
            return None
        self._health.job_started(job.id)
        try:
            finished = run_job(context, job).job
        finally:
            self._health.job_finished()
        if finished.source_id is None:
            self._reschedule(finished)
        return finished

    def run(self, stop: threading.Event) -> None:
        """
        Start, then run jobs until *stop* is set; always close.

        :param stop: Set it (e.g. on SIGTERM) to stop after the current
            job.
        :raises LeaseLostError: If the lease connection is lost.
        """
        self._stop = stop
        try:
            if not self.start():
                return
            while not stop.is_set():
                self.step(self._options.fallback_seconds)
        finally:
            self.close()

    def close(self) -> None:
        """
        Stop the heartbeat, record the stop and release the lease.

        The stop is recorded best effort: a database that is gone
        cannot be told, and the row then goes stale.
        """
        options = self._options
        self._heartbeat.stop()
        if self._context is not None:
            self._parts.best_effort(
                lambda store: store.stop_runner(
                    options.namespace, options.instance_id
                ),
                "stop not recorded",
            )
            self._context = None
        self._parts.lease.release()
        logger.info("runner of namespace %s stopped", options.namespace)

    def _started(self) -> JobContext:
        """
        Return the job context of a started runner.

        :returns: The context.
        :raises RuntimeError: If the runner is not started.
        """
        if self._context is None:
            raise RuntimeError("the runner is not started")
        return self._context

    def _wait_for(
        self, ready: Callable[[], bool], pause: float, message: str
    ) -> bool:
        """
        Retry a check until it passes or the stop event is set.

        The liveness file is touched before each attempt and during the
        pause, while the waiting loop is healthy.

        :param ready: The check.
        :param pause: Seconds between two attempts.
        :param message: Logged after each failed attempt.
        :returns: Whether the check passed.
        """
        while not self._stop.is_set():
            self._keep_alive()
            if ready():
                return True
            logger.info("%s (namespace %s)", message, self._options.namespace)
            self._rest(pause)
        return False

    def _keep_alive(self) -> None:
        """
        Touch the liveness file if the waiting loop is healthy.

        Healthy means the loop went round within
        :data:`~app.services.runner_status.STALE_AFTER_SECONDS` of its
        previous round
        (:meth:`~app.services.runner_heartbeat.LoopHealth.healthy`): an
        attempt that hangs, or took that long, leaves the file to go
        stale.
        """
        self._heartbeat.keep_alive()
        self._health.progress()

    def _rest(self, seconds: float) -> None:
        """
        Pause between two attempts, keeping the liveness file fresh.

        :param seconds: The pause; it is cut into slices of at most
            :data:`~app.services.runner_status.HEARTBEAT_SECONDS`.
        """
        remaining = seconds
        while remaining > 0:
            pause = min(remaining, HEARTBEAT_SECONDS)
            if self._stop.wait(pause):
                return
            remaining -= pause
            if remaining > 0:
                self._keep_alive()

    def _job_context(self) -> JobContext:
        """
        Sync the namespace and build the context of its jobs.

        The problems the sync found are logged like the configuration's.

        :returns: The context.
        """
        parts = self._parts
        scope = sync_namespace(
            parts.provider, parts.config, self._options.namespace
        )
        log_config_problems(scope.problems)
        return JobContext(
            parts.provider,
            scope,
            parts.polling(scope),
            self._options.instance_id,
        )

    def _recover(self) -> None:
        """Fail the jobs a lost runner left running; record this one."""
        options = self._options
        with self._parts.provider.unit_of_work() as store:
            lost = store.fail_running_poll_jobs(options.namespace, _LOST)
            store.upsert_runner(
                RunnerStart(
                    namespace=options.namespace,
                    instance_id=options.instance_id,
                    version=options.version,
                    poll_interval_minutes=options.poll_interval_minutes,
                )
            )
        if lost:
            logger.warning("%d job(s) of a lost runner failed", lost)

    def _enqueue_schedule(self) -> None:
        """Request a scheduled poll of the whole namespace."""
        request = PollJobRequest(
            namespace=self._options.namespace,
            source_id=None,
            trigger=PollTrigger.SCHEDULE,
        )
        with self._parts.provider.unit_of_work() as store:
            store.enqueue_poll_job(request)

    def _schedule_if_due(self) -> None:
        """Enqueue a scheduled poll when the interval has passed."""
        due = self._next_poll
        if due is None or self._parts.clock() < due:
            return
        self._enqueue_schedule()
        self._next_poll = None

    def _reschedule(self, finished: PollJob) -> None:
        """
        Count the interval from a finished whole-namespace job.

        :param finished: The job, ``done`` or ``failed``.
        """
        minutes = self._options.poll_interval_minutes
        due_at = None
        if minutes > 0 and finished.finished_at is not None:
            self._next_poll = self._parts.clock() + minutes * 60
            due_at = finished.finished_at + datetime.timedelta(minutes=minutes)
        with self._parts.provider.unit_of_work() as store:
            store.set_next_poll(
                self._options.namespace, self._options.instance_id, due_at
            )

    def _prune_if_due(self) -> None:
        """Delete old finished jobs, at most once per prune interval."""
        now = self._parts.clock()
        if now < self._next_prune:
            return
        with self._parts.provider.unit_of_work() as store:
            pruned = store.prune_poll_jobs(self._options.namespace, RETENTION)
        self._next_prune = now + PRUNE_EVERY_SECONDS
        if pruned:
            logger.info("pruned %d old poll job(s)", pruned)

    def _idle(self, max_wait: float) -> None:
        """
        Wait for a NOTIFY of this namespace, the stop event or a timeout.

        Waits in slices of at most one second; between them the stop
        event and the lease are checked and the loop's health renewed.

        :param max_wait: Longest wait in seconds.
        :raises LeaseLostError: If the lease connection is lost.
        """
        lease = self._parts.lease
        remaining = max_wait
        while not self._stop.is_set():
            pause = min(_SLICE_SECONDS, max(remaining, 0.0))
            if lease.wait(pause):
                return
            self._health.progress()
            remaining -= pause
            if remaining <= 0:
                return
            lease.check()
