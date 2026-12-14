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
tokens: they open the sources of their namespace, with that namespace's
secrets, and never take a push. Both build the namespace's
:class:`~app.services.polling.PollingService` through
:func:`polling_service`.

The writes a runner may skip (:class:`BestEffortWrites`) catch the
database errors here, so the services never see the database library.

Public API: :data:`LIVENESS_PATH`, :func:`load_runner_catalog`,
:func:`new_instance_id`, :func:`polling_service`, :func:`open_lease`,
:func:`job_context`, :class:`BestEffortWrites`, :func:`build_runner`.
"""

import functools
import logging
import os
import secrets
import socket
from collections.abc import Callable
from dataclasses import dataclass, replace

from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import CatalogConfig, SourceRegistration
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
from app.services.registrations import IngestScope
from app.services.runner_heartbeat import LIVENESS_PATH
from app.storage.port import CatalogStore, CatalogStoreProvider
from app.storage.postgres.migrations import schema_at_head
from app.storage.postgres.runner_lease import RunnerLease

logger = logging.getLogger(__name__)


def _for_runner(
    source: SourceRegistration, namespace: str
) -> SourceRegistration:
    """
    Strip what a runner of *namespace* must not hold from a registration.

    :param source: A registration as loaded, with its adapter opener.
    :param namespace: The runner's namespace.
    :returns: The registration without push tokens, and without an
        opener unless it is one of *namespace*; its binding stays, so it
        stays pollable.
    """
    binding = source.binding
    if binding is not None and source.namespace != namespace:
        binding = replace(binding, open_adapter=None)
    return replace(source, push_tokens=(), binding=binding)


def load_runner_catalog(settings: Settings, namespace: str) -> CatalogConfig:
    """
    Load ``catalog.yaml`` as the runner of one namespace needs it.

    Only the registrations of *namespace* keep their adapter openers,
    and no registration keeps its push tokens: a runner never takes a
    push, and never opens a source of another namespace, even when that
    namespace's secrets are in its environment.

    :param settings: Application settings.
    :param namespace: The runner's namespace.
    :returns: The configuration (never raises for bad content).
    :raises app.errors.ConfigurationError: If an extra CA path cannot be
        loaded.
    """
    config = load_catalog(settings, openers=True)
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


def polling_service(
    provider: CatalogStoreProvider, scope: IngestScope
) -> PollingService:
    """
    Build the polling service of one namespace.

    :param provider: Storage provider.
    :param scope: The namespace's registrations as synced
        (:func:`~app.services.registrations.sync_namespace`).
    :returns: The service.
    """
    return PollingService(provider, scope)


def open_lease(settings: Settings, namespace: str) -> RunnerLease:
    """
    Prepare a namespace's runner lease (enter it to connect).

    :param settings: Application settings.
    :param namespace: The namespace.
    :returns: The lease, not yet connected.
    """
    return RunnerLease(str(settings.database_url), namespace)


def job_context(
    provider: CatalogStoreProvider, scope: IngestScope
) -> JobContext:
    """
    Build the context to run one namespace's jobs in this process.

    :param provider: Storage provider.
    :param scope: The namespace's registrations as synced.
    :returns: The context, with a fresh instance id.
    """
    return JobContext(
        provider, scope, polling_service(provider, scope), new_instance_id()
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
    settings: Settings, config: CatalogConfig, namespace: str, lease: Lease
) -> IngestRunner:
    """
    Build the ingest runner of a namespace.

    :param settings: Application settings (database, version, poll
        interval).
    :param config: The configuration from :func:`load_runner_catalog`.
    :param namespace: A configured namespace.
    :param lease: The namespace's lease, entered.
    :returns: The runner, not started.
    """
    provider = build_store_provider(settings)
    parts = RunnerParts(
        provider=provider,
        config=config,
        lease=lease,
        schema_ready=functools.partial(
            schema_at_head, str(settings.database_url)
        ),
        polling=functools.partial(polling_service, provider),
        best_effort=BestEffortWrites(provider),
    )
    options = RunnerOptions(
        namespace=namespace,
        instance_id=new_instance_id(),
        version=settings.version,
        poll_interval_minutes=settings.poll_interval_minutes,
        liveness_path=LIVENESS_PATH,
    )
    return IngestRunner(parts, options)
