"""
Poll jobs and ingest runners.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`PollJobStore` and
:class:`RunnerStore` only to compose the store; services depend on
:mod:`app.storage.port`.

Every read takes the caller's :class:`~app.domain.visibility.Visibility`;
jobs and runners are visible only where it is ``full``, like
registrations. The writes are the runner's and the enqueuing caller's
own bookkeeping.

Public API: :class:`PollJobStore`, :class:`RunnerStore`.
"""

import datetime
import uuid
from collections.abc import Sequence
from typing import Protocol

from app.domain.visibility import Visibility
from app.storage.job_values import (
    JobError,
    JobOutcome,
    PollJob,
    PollJobRequest,
    RunnerActivity,
    RunnerRecord,
    RunnerStart,
)


class PollJobStore(Protocol):
    """Poll jobs: enqueue, claim, hold, finish, prune and read."""

    def enqueue_poll_job(self, request: PollJobRequest) -> PollJob:
        """
        Add a pending job, or return the pending job that covers it.

        A pending job of the same namespace and registration (or of the
        whole namespace, for a whole-namespace request) is returned
        instead of a new one; so is a pending whole-namespace job for a
        single-registration request. Notifies the namespace's runner
        when the unit of work commits, also when a pending job is
        returned.

        :param request: The request.
        :returns: The new or the covering pending job.
        """
        ...

    def claim_next_poll_job(
        self, namespace: str, runner_id: str
    ) -> PollJob | None:
        """
        Claim the oldest pending job of a namespace.

        Jobs another unit of work is claiming are skipped, so two
        claimers never get the same job.

        :param namespace: The runner's namespace.
        :param runner_id: The claiming runner's instance id.
        :returns: The job, now ``running``; ``None`` if none is pending.
        """
        ...

    def claim_poll_job(
        self, job_id: uuid.UUID, runner_id: str
    ) -> PollJob | None:
        """
        Claim one pending job by id.

        :param job_id: Job id.
        :param runner_id: The claiming process's instance id.
        :returns: The job, now ``running``; ``None`` if it is not
            pending.
        """
        ...

    def finish_poll_job(
        self,
        job_id: uuid.UUID,
        outcome: Sequence[JobOutcome],
        error: JobError | None,
    ) -> PollJob:
        """
        End a running job: ``failed`` with an error, else ``done``.

        :param job_id: Job id.
        :param outcome: One entry per polled registration.
        :param error: Why the job failed as a whole, or ``None``.
        :returns: The finished job.
        :raises LookupError: If the job is not running.
        """
        ...

    def hold_poll_job(self, job_id: uuid.UUID, runner_id: str) -> bool:
        """
        Lock a running job for the unit of work, if *runner_id* owns it.

        Fences the writes of a job: a unit of work that writes for a
        job holds it first and writes nothing when this returns
        ``False``. :meth:`fail_running_poll_jobs` locks the same job, so
        it waits for a unit of work that holds the job, and a unit of
        work that starts after it finds the job failed.

        :param job_id: Job id.
        :param runner_id: The process that claimed the job.
        :returns: Whether the job is still running and claimed by
            *runner_id*.
        """
        ...

    def fail_running_poll_jobs(self, namespace: str, error: JobError) -> int:
        """
        Fail every running job of a namespace (its runner was lost).

        :param namespace: Namespace id.
        :param error: The error to record.
        :returns: How many jobs were failed.
        """
        ...

    def prune_poll_jobs(
        self, namespace: str, older_than: datetime.timedelta
    ) -> int:
        """
        Delete the finished jobs of a namespace that ended long ago.

        Pending and running jobs are kept. Age is measured by the
        database clock.

        :param namespace: Namespace id.
        :param older_than: Retention.
        :returns: How many jobs were deleted.
        """
        ...

    def get_poll_job(
        self, job_id: uuid.UUID, *, visibility: Visibility
    ) -> PollJob | None:
        """
        Fetch one visible job.

        :param job_id: Job id.
        :param visibility: What the caller may see (``full`` only).
        :returns: The job, or ``None`` (also when it is hidden).
        """
        ...

    def list_poll_jobs(
        self, per_namespace: int, *, visibility: Visibility
    ) -> list[PollJob]:
        """
        List the newest jobs of each visible namespace.

        :param per_namespace: How many jobs per namespace, at most.
        :param visibility: What the caller may see (``full`` only).
        :returns: The jobs, by namespace, newest first in each.
        """
        ...


class RunnerStore(Protocol):
    """The ingest runner rows, one per namespace."""

    def upsert_runner(self, runner: RunnerStart) -> None:
        """
        Record that a runner started; replaces the namespace's row.

        The heartbeat and start time are the database's ``now()``; the
        runner is ``idle``, with no job and no next poll.

        :param runner: The starting runner.
        """
        ...

    def heartbeat_runner(
        self,
        namespace: str,
        instance_id: str,
        activity: RunnerActivity,
        job_id: uuid.UUID | None,
    ) -> bool:
        """
        Record a heartbeat of a running runner.

        :param namespace: Its namespace.
        :param instance_id: Its process; another runner's row is left
            alone.
        :param activity: What it is doing.
        :param job_id: The job it runs, if any.
        :returns: Whether the row was this runner's and not stopped.
        """
        ...

    def set_next_poll(
        self,
        namespace: str,
        instance_id: str,
        at: datetime.datetime | None,
    ) -> None:
        """
        Record when the runner's next scheduled poll is due.

        :param namespace: Its namespace.
        :param instance_id: Its process.
        :param at: The time, ``None`` without a schedule.
        """
        ...

    def stop_runner(self, namespace: str, instance_id: str) -> None:
        """
        Record that a runner stopped.

        :param namespace: Its namespace.
        :param instance_id: Its process; another runner's row is left
            alone.
        """
        ...

    def list_runners(
        self, stale_after: datetime.timedelta, *, visibility: Visibility
    ) -> list[RunnerRecord]:
        """
        List the runner rows of the visible namespaces.

        :param stale_after: A runner whose heartbeat is older, by the
            database clock, is not alive.
        :param visibility: What the caller may see (``full`` only).
        :returns: The rows, by namespace.
        """
        ...
