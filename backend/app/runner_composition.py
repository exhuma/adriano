"""
Composition root of the ingest runner and of ``adriano poll``.

Wires settings, the catalog configuration, storage, the runner lease
and the polling service for the processes that poll a namespace:
``adriano runner`` (:mod:`app.cli.runner`) and the one-shot ``adriano
poll`` (:mod:`app.cli.poll`), which runs one job on the runner's code
path (:mod:`app.services.ingest_jobs`). Kept apart from
:mod:`app.composition`, which wires the web process.

Both load the catalog (:func:`load_runner_catalog`) with the adapter
openers of their namespace's registrations only, and without push
tokens, whose env vars they never read: they open the sources of their
namespace, with that namespace's secrets, and never take a push. Both
sync the namespace and build the context of its jobs with
:func:`job_context`.

The writes a runner may skip (:class:`BestEffortWrites`) catch the
database errors here, so the services never see the database library.

Public API: :func:`load_runner_catalog`, :func:`new_instance_id`,
:func:`open_lease`, :func:`job_context`, :class:`BestEffortWrites`,
:func:`build_runner`.
"""

import functools
import logging
import os
import secrets
import socket
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import (
    CatalogConfig,
    SourceRegistration,
    log_config_problems,
)
from app.composition import build_store_provider, load_catalog
from app.config import Settings
from app.services.ingest_jobs import JobContext
from app.services.ingest_runner import (
    IngestRunner,
    Lease,
    RunnerOptions,
    RunnerParts,
)
from app.services.polling import PollingService
from app.services.registrations import sync_namespace
from app.storage.port import CatalogStore, CatalogStoreProvider
from app.storage.postgres.migrations import schema_at_head
from app.storage.postgres.runner_lease import RunnerLease

logger = logging.getLogger(__name__)


def _for_runner(
    source: SourceRegistration, namespace: str
) -> SourceRegistration:
    """
    Strip the opener of another namespace's registration.

    :param source: A registration as loaded, with its adapter opener.
    :param namespace: The runner's namespace.
    :returns: The registration without an opener unless it is one of
        *namespace*; its binding stays, so it stays pollable.
    """
    binding = source.binding
    if binding is None or source.namespace == namespace:
        return source
    return replace(source, binding=replace(binding, open_adapter=None))


def load_runner_catalog(settings: Settings, namespace: str) -> CatalogConfig:
    """
    Load ``catalog.yaml`` as the runner of one namespace needs it.

    Only the registrations of *namespace* keep their adapter openers,
    and push tokens are not resolved at all (their env vars are never
    read): a runner never takes a push, and never opens a source of
    another namespace, even when that namespace's secrets are in its
    environment.

    :param settings: Application settings.
    :param namespace: The runner's namespace.
    :returns: The configuration (never raises for bad content).
    :raises app.errors.ConfigurationError: If an extra CA path cannot be
        loaded.
    """
    config = load_catalog(settings, openers=True, push_tokens=False)
    return replace(
        config,
        sources=tuple(_for_runner(s, namespace) for s in config.sources),
    )


def new_instance_id() -> str:
    """
    Name this process for the runner row and the jobs it claims.

    :returns: ``host:pid:random``.
    """
    return f"{socket.gethostname()}:{os.getpid()}:{secrets.token_hex(3)}"


def open_lease(settings: Settings, namespace: str) -> RunnerLease:
    """
    Prepare a namespace's runner lease (enter it to connect).

    :param settings: Application settings.
    :param namespace: The namespace.
    :returns: The lease, not yet connected.
    """
    return RunnerLease(str(settings.database_url), namespace)


def job_context(
    provider: CatalogStoreProvider,
    config: CatalogConfig,
    namespace: str,
    instance_id: str,
) -> JobContext:
    """
    Sync a namespace and build the context to run its jobs.

    The problems the sync found (a registration frozen because it moved,
    or because another namespace holds its id) are logged like the
    configuration's.

    :param provider: Storage provider.
    :param config: The configuration from :func:`load_runner_catalog`.
    :param namespace: A configured namespace.
    :param instance_id: The process that claims the jobs
        (:func:`new_instance_id`).
    :returns: The context.
    :raises ValueError: If *namespace* is not configured.
    """
    scope = sync_namespace(provider, config, namespace)
    log_config_problems(scope.problems)
    return JobContext(
        provider, scope, PollingService(provider, scope), instance_id
    )


@dataclass(frozen=True, slots=True)
class BestEffortWrites:
    """
    Runs the runner-row writes that may be skipped.

    Implements :class:`app.services.runner_heartbeat.BestEffort`: a
    database error is logged by its type and the write is skipped.

    :param provider: Storage provider.
    """

    provider: CatalogStoreProvider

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
        try:
            with self.provider.unit_of_work() as store:
                return write(store)
        except SQLAlchemyError as exc:
            logger.warning("%s: %s", skipped, type(exc).__name__)
            return None


def build_runner(
    settings: Settings,
    config: CatalogConfig,
    namespace: str,
    lease: Lease,
    liveness_path: Path,
) -> IngestRunner:
    """
    Build the ingest runner of a namespace.

    :param settings: Application settings (database, version, poll
        interval).
    :param config: The configuration from :func:`load_runner_catalog`.
    :param namespace: A configured namespace.
    :param lease: The namespace's lease, entered.
    :param liveness_path: The file the runner's heartbeat touches.
    :returns: The runner, not started.
    """
    provider = build_store_provider(settings)
    parts = RunnerParts(
        provider=provider,
        lease=lease,
        schema_ready=functools.partial(
            schema_at_head, str(settings.database_url)
        ),
        context=functools.partial(job_context, provider, config),
        best_effort=BestEffortWrites(provider),
    )
    options = RunnerOptions(
        namespace=namespace,
        instance_id=new_instance_id(),
        version=settings.version,
        poll_interval_minutes=settings.poll_interval_minutes,
        liveness_path=liveness_path,
    )
    return IngestRunner(parts, options)
