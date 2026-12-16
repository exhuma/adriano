"""
Poll orchestration: list, skip unchanged, fetch, ingest, reconcile, log.

:class:`PollingService` polls the registrations of one namespace
(:class:`~app.services.registrations.IngestScope`) in configuration
order; nothing it does reaches another namespace. One poll run (all
pollable registrations of the scope for :meth:`~PollingService.
poll_all`, one for :meth:`~PollingService.poll_source`) has three
phases:

1. **Run log** -- per registration, an ``intake_run`` row is started in
   its own unit of work, so it survives a rollback of the ingest
   transaction.
2. **Collect** (no transaction held, no lock), registration by
   registration, with :class:`~app.services.poll_collect.PollCollector`
   -- open the adapter
   (:attr:`~app.sources.registry.SourceBinding.open_adapter`), list
   projects, list each project's documents with the stored change
   tokens (bounded concurrency), fetch only changed documents (bounded
   concurrency) and prepare them with the shared ingest path
   (:func:`app.services.ingest.prepare_document`).
3. **Apply** -- registration by registration, in configuration order,
   under :meth:`~app.storage.port.CatalogStoreProvider.
   lock_registration` (one transaction each):
   :func:`app.services.poll_apply.apply_plan` applies the UUID holder
   rule (moves included), rewrites change tokens of unchanged
   documents whose token moved, deletes published rows whose file is
   gone and maintains the not-indexed list. Every registration's
   findings are known to every apply of the run
   (:class:`~app.services.poll_apply.PollRun`), so a file that moved
   between registrations of the namespace keeps its identity.

Finally, in a separate unit of work per registration, the run is
finished and the registration's ``last_attempt_at / last_success_at /
last_status / last_error`` are set.

**Fence.** The caller may pass a fence
(:data:`Fence`): every unit of work that writes for the run (the run
log, the apply, the finish, and clearing removed registrations) calls
it first, inside its transaction, and the fence raises
:class:`~app.errors.LeaseLostError` when the caller no longer owns the
poll. That error is not a registration's failure: it ends the run at
once, without writing anything more.

Reconciliation rules: nothing is deleted unless the project listing was
complete; within a project, nothing is deleted unless its document
listing was complete. A vanished project (complete project listing)
loses its published rows, except a project named by a project issue
that keeps its records (not found or unavailable): such an issue only
ever affects its own project. Every project issue is reported and makes
the run ``partial``. Candidates are never deleted by polling.
:meth:`~PollingService.poll_all` also clears the not-indexed entries of
the namespace's registrations that are no longer configured.

Statuses: ``failed`` when no project listing could be produced, the
adapter could not be opened or the write failed (prior content is kept);
``partial`` when any listing was incomplete or any fetch failed;
otherwise ``ok``. A failure in one registration never affects others.

Public API: :data:`DEFAULT_CONCURRENCY`, :data:`Fence`, :func:`no_fence`,
:class:`PollingService`, and
re-exported from :mod:`app.services.poll_plan`: :class:`PollProblem`,
:class:`PollCounts`, :class:`PollOutcome`.
"""

import datetime
import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field

from app.catalog_config import SourceRegistration
from app.domain.frontmatter import JsonValue
from app.errors import LeaseLostError
from app.services.poll_apply import (
    PollRun,
    apply_plan,
    clear_removed_sources,
)
from app.services.poll_collect import PollCollector
from app.services.poll_plan import (
    PollCounts,
    PollOutcome,
    PollPlan,
    PollProblem,
)
from app.services.registrations import IngestScope
from app.sources.port import (
    SourceError,
    SourceSecretMissingError,
)
from app.storage.port import (
    CatalogStore,
    CatalogStoreProvider,
    IntakeKind,
    IntakeStatus,
    PollStatus,
)

__all__ = [
    "DEFAULT_CONCURRENCY",
    "Fence",
    "no_fence",
    "PollCounts",
    "PollOutcome",
    "PollProblem",
    "PollingService",
]

#: Default bound for concurrent listings and fetches per registration.
DEFAULT_CONCURRENCY = 8

_MAX_STORED_PROBLEMS = 100

_INTAKE_STATUS = {
    PollStatus.OK: IntakeStatus.OK,
    PollStatus.PARTIAL: IntakeStatus.PARTIAL,
    PollStatus.FAILED: IntakeStatus.FAILED,
}

logger = logging.getLogger(__name__)


type Clock = Callable[[], datetime.datetime]

#: Called first in each writing unit of work of a poll run, with its
#: store; raises :class:`~app.errors.LeaseLostError` to stop the run.
type Fence = Callable[[CatalogStore], None]


def no_fence(store: CatalogStore) -> None:
    """
    Let every write of the run through (no fence).

    :param store: Store of the unit of work.
    """


def _utcnow() -> datetime.datetime:
    """
    Read the current time.

    :returns: Timezone-aware UTC now.
    """
    return datetime.datetime.now(datetime.UTC)


@dataclass(slots=True)
class _Job:
    """
    One registration's part of a poll run.

    :param source: The registration.
    :param run_id: Its intake run id.
    :param attempted_at: When its poll started.
    :param plan: What it collected.
    :param status: ``FAILED`` once something failed, else ``None``.
    """

    source: SourceRegistration
    run_id: uuid.UUID
    attempted_at: datetime.datetime
    plan: PollPlan = field(default_factory=PollPlan)
    status: PollStatus | None = None

    @property
    def final_status(self) -> PollStatus:
        """
        The poll status of the registration.

        :returns: ``FAILED``, else ``PARTIAL`` or ``OK``.
        """
        if self.status is not None:
            return self.status
        return PollStatus.OK if self.plan.complete else PollStatus.PARTIAL


class PollingService:
    """
    Polls the source registrations of one namespace into the catalog.

    :param provider: Storage provider.
    :param scope: The namespace and its registrations, from the
        effective configuration.
    :param concurrency: Bound for concurrent listings and fetches.
    :param clock: Time source for ``last_attempt_at``.
    """

    def __init__(
        self,
        provider: CatalogStoreProvider,
        scope: IngestScope,
        *,
        concurrency: int = DEFAULT_CONCURRENCY,
        clock: Clock = _utcnow,
    ) -> None:
        """
        Store the collaborators.

        :param provider: Storage provider.
        :param scope: The namespace and its registrations.
        :param concurrency: Bound for concurrent listings and fetches.
        :param clock: Time source.
        """
        self._provider = provider
        self._collector = PollCollector(provider, max(1, concurrency))
        self._namespace = scope.namespace
        self._sources = tuple(sorted(scope.sources, key=lambda s: s.position))
        self._clock = clock

    async def poll_all(
        self, *, trigger: JsonValue = None, fence: Fence = no_fence
    ) -> list[PollOutcome]:
        """
        Poll every pollable registration of the scope, in order.

        :param trigger: Who triggered the poll (stored, no secrets).
        :param fence: Checked first in each writing unit of work.
        :returns: One outcome per pollable registration.
        :raises LeaseLostError: If the fence refused a write.
        """
        with self._provider.unit_of_work() as store:
            fence(store)
            clear_removed_sources(
                store, self._namespace, (s.id for s in self._sources)
            )
        sources = [source for source in self._sources if source.pollable]
        return await self._poll(sources, trigger, fence)

    async def poll_source(
        self,
        source_id: str,
        *,
        trigger: JsonValue = None,
        fence: Fence = no_fence,
    ) -> PollOutcome:
        """
        Poll one registration.

        Check the request first
        (:func:`app.services.ingest_jobs.request_problem`): this only
        polls a registration that can be polled.

        :param source_id: A pollable registration of the scope.
        :param trigger: Who triggered the poll (stored, no secrets).
        :param fence: Checked first in each writing unit of work.
        :returns: The outcome.
        :raises ValueError: If the scope has no such pollable
            registration.
        :raises LeaseLostError: If the fence refused a write.
        """
        source = next(
            (s for s in self._sources if s.id == source_id and s.pollable),
            None,
        )
        if source is None:
            raise ValueError(f"{source_id!r} is not a pollable registration")
        return (await self._poll([source], trigger, fence))[0]

    async def _poll(
        self,
        sources: Sequence[SourceRegistration],
        trigger: JsonValue,
        fence: Fence,
    ) -> list[PollOutcome]:
        """
        Collect every registration, then apply them in order.

        :param sources: Pollable registrations, in configuration order.
        :param trigger: Who triggered the poll.
        :param fence: Checked first in each writing unit of work.
        :returns: One outcome per registration.
        :raises LeaseLostError: If the fence refused a write.
        """
        jobs: list[_Job] = []
        for source in sources:
            attempted_at = self._clock()
            with self._provider.unit_of_work() as store:
                fence(store)
                run = store.start_intake_run(
                    source.id, IntakeKind.POLL, identity=trigger
                )
            job = _Job(source, run.id, attempted_at)
            await self._guarded(job, self._collector.collect(source, job.plan))
            jobs.append(job)
        run_state = PollRun(frozenset(s.id for s in self._sources))
        for job in jobs:
            if job.status is None:
                run_state.add(job.source.position, job.plan)
        outcomes = []
        for job in jobs:
            if job.status is None:
                await self._guarded(job, self._apply(job, run_state, fence))
            outcomes.append(self._finish(job, fence))
        return outcomes

    async def _guarded(self, job: _Job, step: Awaitable[None]) -> None:
        """
        Run one step of a registration, turning failures into ``failed``.

        A refused fence is not the registration's failure: it ends the
        run.

        :param job: The registration's job.
        :param step: The collect or apply coroutine.
        :raises LeaseLostError: If the fence refused a write.
        """
        source_id, plan = job.source.id, job.plan
        try:
            await step
        except LeaseLostError:
            raise
        except SourceError as exc:
            logger.warning("poll %s failed: %s", source_id, exc.message)
            code = "source_error"
            if isinstance(exc, SourceSecretMissingError):
                code = exc.code or code
            plan.problems.append(PollProblem(code=code, message=exc.message))
            job.status = PollStatus.FAILED
        except Exception:
            logger.exception("poll %s failed unexpectedly", source_id)
            plan.problems.append(
                PollProblem(
                    code="internal_error",
                    message="unexpected error; see the server log",
                )
            )
            job.status = PollStatus.FAILED

    async def _apply(self, job: _Job, run_state: PollRun, fence: Fence) -> None:
        """
        Apply one registration's plan under its lock, behind the fence.

        :param job: The registration's job.
        :param run_state: Knowledge of the whole run.
        :param fence: Checked once the registration is locked.
        """
        with self._provider.lock_registration(job.source.id) as store:
            fence(store)
            apply_plan(store, job.plan, run_state, job.source)

    def _finish(self, job: _Job, fence: Fence) -> PollOutcome:
        """
        Finish the run and update the registration poll status.

        :param job: The registration's job.
        :param fence: Checked first in the unit of work.
        :returns: The outcome.
        """
        status, plan = job.final_status, job.plan
        problems: list[JsonValue] = [
            p.to_json() for p in plan.problems[:_MAX_STORED_PROBLEMS]
        ]
        with self._provider.unit_of_work() as store:
            fence(store)
            store.finish_intake_run(
                job.run_id,
                _INTAKE_STATUS[status],
                counts=plan.counts.to_json(),
                errors=problems or None,
            )
            store.update_poll_status(
                job.source.id,
                status,
                job.attempted_at,
                None if status is PollStatus.OK else {"problems": problems},
            )
        logger.info(
            "poll %s finished: %s %s", job.source.id, status, plan.counts
        )
        return PollOutcome(
            source_id=job.source.id,
            status=status,
            run_id=job.run_id,
            counts=plan.counts,
            problems=tuple(plan.problems),
        )
