"""
Poll-job and ingest-runner methods of the PostgreSQL store.

A mixin of :class:`~app.storage.postgres.store.PostgresCatalogStore`,
kept apart to keep the store module small. It delegates each method of
:class:`~app.storage.port_jobs.PollJobStore` and
:class:`~app.storage.port_jobs.RunnerStore` to
:mod:`~app.storage.postgres.poll_jobs` or
:mod:`~app.storage.postgres.runners`.

Public API: :class:`JobStoreMixin`.
"""

import datetime
import uuid
from collections.abc import Sequence

from sqlalchemy.orm import Session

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
from app.storage.postgres import poll_jobs, runners


class JobStoreMixin:
    """
    Poll jobs and runner rows on the store's unit-of-work session.

    See :mod:`app.storage.port_jobs` for the operation contracts.
    """

    _session: Session

    def enqueue_poll_job(self, request: PollJobRequest) -> PollJob:
        """See :meth:`app.storage.port.CatalogStore.enqueue_poll_job`."""
        return poll_jobs.enqueue_poll_job(self._session, request)

    def claim_next_poll_job(
        self, namespace: str, runner_id: str
    ) -> PollJob | None:
        """See :meth:`app.storage.port.CatalogStore.claim_next_poll_job`."""
        return poll_jobs.claim_next_poll_job(
            self._session, namespace, runner_id
        )

    def claim_poll_job(
        self, job_id: uuid.UUID, runner_id: str
    ) -> PollJob | None:
        """See :meth:`app.storage.port.CatalogStore.claim_poll_job`."""
        return poll_jobs.claim_poll_job(self._session, job_id, runner_id)

    def finish_poll_job(
        self,
        job_id: uuid.UUID,
        outcome: Sequence[JobOutcome],
        error: JobError | None,
    ) -> PollJob:
        """See :meth:`app.storage.port.CatalogStore.finish_poll_job`."""
        return poll_jobs.finish_poll_job(self._session, job_id, outcome, error)

    def hold_poll_job(self, job_id: uuid.UUID, runner_id: str) -> bool:
        """See :meth:`app.storage.port.CatalogStore.hold_poll_job`."""
        return poll_jobs.hold_poll_job(self._session, job_id, runner_id)

    def fail_running_poll_jobs(self, namespace: str, error: JobError) -> int:
        """See :meth:`.CatalogStore.fail_running_poll_jobs`."""
        return poll_jobs.fail_running_poll_jobs(self._session, namespace, error)

    def prune_poll_jobs(
        self, namespace: str, older_than: datetime.timedelta
    ) -> int:
        """See :meth:`app.storage.port.CatalogStore.prune_poll_jobs`."""
        return poll_jobs.prune_poll_jobs(self._session, namespace, older_than)

    def get_poll_job(
        self, job_id: uuid.UUID, *, visibility: Visibility
    ) -> PollJob | None:
        """See :meth:`app.storage.port.CatalogStore.get_poll_job`."""
        return poll_jobs.get_poll_job(self._session, job_id, visibility)

    def list_poll_jobs(
        self, per_namespace: int, *, visibility: Visibility
    ) -> list[PollJob]:
        """See :meth:`app.storage.port.CatalogStore.list_poll_jobs`."""
        return poll_jobs.list_poll_jobs(
            self._session, per_namespace, visibility
        )

    def upsert_runner(self, runner: RunnerStart) -> None:
        """See :meth:`app.storage.port.CatalogStore.upsert_runner`."""
        runners.upsert_runner(self._session, runner)

    def heartbeat_runner(
        self,
        namespace: str,
        instance_id: str,
        activity: RunnerActivity,
        job_id: uuid.UUID | None,
    ) -> bool:
        """See :meth:`app.storage.port.CatalogStore.heartbeat_runner`."""
        return runners.heartbeat_runner(
            self._session, namespace, instance_id, activity, job_id
        )

    def set_next_poll(
        self,
        namespace: str,
        instance_id: str,
        at: datetime.datetime | None,
    ) -> None:
        """See :meth:`app.storage.port.CatalogStore.set_next_poll`."""
        runners.set_next_poll(self._session, namespace, instance_id, at)

    def stop_runner(self, namespace: str, instance_id: str) -> None:
        """See :meth:`app.storage.port.CatalogStore.stop_runner`."""
        runners.stop_runner(self._session, namespace, instance_id)

    def list_runners(
        self, stale_after: datetime.timedelta, *, visibility: Visibility
    ) -> list[RunnerRecord]:
        """See :meth:`app.storage.port.CatalogStore.list_runners`."""
        return runners.list_runners(self._session, stale_after, visibility)
