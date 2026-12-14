"""
Composition root: wires settings, configuration, storage and services.

This is the only module that names concrete implementations (the
PostgreSQL store, the default source type registry) and the only place
that hands the process environment to the configuration loader, which
resolves secrets referenced by env var **name** in ``catalog.yaml``.
Both the FastAPI lifespan (:mod:`app.main`) and the CLI
(:mod:`app.cli`) build their object graph here.

:class:`CatalogState` is kept on ``app.state`` and holds the current
:class:`CatalogRuntime`, which routes read through
:func:`get_catalog_runtime`. The registration sync runs at startup;
until it succeeds, polls and pushes are refused
(:meth:`CatalogRuntime.intake_config`). A sync that failed is retried
by the next poll or push (:meth:`CatalogState.intake_config`); one that
was skipped because the catalog file could not be loaded waits for a
restart. Read routes get their storage provider through the
:func:`get_store_provider` dependency, which tests override with a
provider bound to the test database, exactly like
:func:`app.config.get_settings`.

Public API: :class:`SyncStatus`, :class:`CatalogRuntime`,
:data:`SYNC_RETRY_SECONDS`, :class:`CatalogState`, :func:`load_catalog`,
:func:`build_store_provider`, :func:`build_polling_service`,
:func:`start_catalog`, :func:`log_problems`, :func:`get_catalog_state`,
:func:`get_catalog_runtime`, :func:`get_store_provider`,
:func:`build_session_store_provider`, :func:`get_session_store_provider`.
"""

import logging
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from fastapi import Depends, Request
from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import CatalogConfig, load_catalog_config
from app.config import Settings, get_settings
from app.database import get_engine
from app.domain.issues import Severity
from app.errors import RegistrationsNotSyncedError
from app.services.polling import PollingService
from app.services.registrations import IngestScope, sync_registrations
from app.sources.registry import default_registry
from app.storage.port import CatalogStoreProvider
from app.storage.postgres.sessions import PostgresSessionStoreProvider
from app.storage.postgres.store import PostgresStoreProvider
from app.storage.session_port import SessionStoreProvider
from app.tls import ssl_context_from_settings

logger = logging.getLogger(__name__)


class SyncStatus(StrEnum):
    """Outcome of the startup registration sync."""

    SYNCED = "synced"
    SKIPPED = "skipped"
    FAILED = "failed"


#: Why polls and pushes are refused, and the way out, per sync outcome.
_NOT_SYNCED = {
    SyncStatus.FAILED: (
        "the database was unreachable at startup",
        "Adriano retries the sync on the next poll or push once the "
        "database is reachable (at most every 30 seconds)",
    ),
    SyncStatus.SKIPPED: (
        "the catalog file could not be loaded at startup",
        "fix the catalog file (adriano check-config) and restart Adriano",
    ),
}


@dataclass(frozen=True, slots=True)
class CatalogRuntime:
    """
    The catalog configuration and the outcome of its registration sync.

    :param config: Loaded configuration; after a successful sync, the
        effective one (see
        :func:`~app.services.registrations.effective_config`).
    :param sync: Outcome of the registration sync.
    """

    config: CatalogConfig
    sync: SyncStatus

    def intake_config(self) -> CatalogConfig:
        """
        Return the configuration that polls and pushes may act on.

        Only a successful sync makes the configuration agree with the
        stored registrations: it keeps each registration in the
        namespace it was stored with. Without it, a registration the
        file moved to another namespace would be polled or pushed to
        under the new namespace's grants.

        :returns: The effective configuration.
        :raises RegistrationsNotSyncedError: If the sync failed or was
            skipped (code ``registrations_not_synced``).
        """
        if self.sync is SyncStatus.SYNCED:
            return self.config
        cause, remedy = _NOT_SYNCED[self.sync]
        raise RegistrationsNotSyncedError(
            f"source registrations are not synced because {cause}; "
            "polls and pushes are refused",
            code="registrations_not_synced",
            hint=remedy,
        )


#: Shortest time, in seconds, between two attempts of the registration
#: sync; the startup sync counts as the first one.
SYNC_RETRY_SECONDS = 30.0

#: Monotonic time in seconds (:func:`time.monotonic`).
type Clock = Callable[[], float]


class CatalogState:
    """
    The current :class:`CatalogRuntime` of the process.

    The next poll or push after a failed sync retries it
    (:meth:`intake_config`): one retry at a time, and at least
    :data:`SYNC_RETRY_SECONDS` after the previous attempt ended. A
    request that finds a retry running does not wait for it. A skipped
    sync is never retried: the catalog file is read only at startup.

    The runtime is immutable and replaced whole: a successful retry
    builds the new runtime first, then rebinds ``runtime`` in one
    assignment. Readers take the reference once and keep it
    (:func:`get_catalog_runtime` is cached per request, and
    :meth:`intake_config` acts on the runtime it read or the one its
    retry built), so a request never sees a mix of the old and the new
    state. The two differ only in their sources; namespaces and grants
    are the same.

    :param runtime: The runtime built at startup.
    :param clock: Time source of the retry interval (tests).
    """

    __slots__ = ("_clock", "_last_attempt", "_lock", "runtime")

    def __init__(
        self, runtime: CatalogRuntime, clock: Clock = time.monotonic
    ) -> None:
        """
        Hold *runtime*; the sync that built it is the latest attempt.

        :param runtime: The runtime built at startup.
        :param clock: Time source.
        """
        self.runtime = runtime
        self._clock = clock
        self._lock = threading.Lock()
        self._last_attempt = clock()

    def intake_config(self, provider: CatalogStoreProvider) -> CatalogConfig:
        """
        Return the configuration polls and pushes may act on.

        Retries a failed sync first when one is due.

        :param provider: Storage provider of the request.
        :returns: The effective configuration.
        :raises RegistrationsNotSyncedError: If the registrations are
            not synced: the sync was skipped, the retry failed, was not
            due yet or is running for another request.
        """
        runtime = self.runtime
        if runtime.sync is SyncStatus.FAILED:
            runtime = self._retry(runtime, provider)
        return runtime.intake_config()

    def _retry(
        self, seen: CatalogRuntime, provider: CatalogStoreProvider
    ) -> CatalogRuntime:
        """
        Retry the sync unless another request is already retrying.

        Never waits for the lock: a request that finds a retry running
        keeps the runtime it read.

        :param seen: The runtime the request read.
        :param provider: Storage provider.
        :returns: The runtime to act on.
        """
        if not self._lock.acquire(blocking=False):
            return seen
        try:
            return self._retry_locked(provider)
        finally:
            self._lock.release()

    def _retry_locked(self, provider: CatalogStoreProvider) -> CatalogRuntime:
        """
        Retry the sync if it still failed and is due; hold the lock.

        :param provider: Storage provider.
        :returns: The current runtime, new if the sync ran.
        """
        current = self.runtime
        due = self._clock() - self._last_attempt >= SYNC_RETRY_SECONDS
        if current.sync is not SyncStatus.FAILED or not due:
            return current
        try:
            retried = _sync(provider, current.config)
        finally:
            self._last_attempt = self._clock()
        if retried.sync is SyncStatus.SYNCED:
            logger.info("source registrations synced on retry")
        self.runtime = retried
        return retried


def load_catalog(settings: Settings, *, openers: bool = True) -> CatalogConfig:
    """
    Load ``catalog.yaml`` with the default source types.

    Network sources use the shared outbound TLS context
    (:func:`app.tls.ssl_context_from_settings`).

    :param settings: Application settings.
    :param openers: ``False`` loads the registrations without adapter
        openers (a process that never polls); they stay pollable.
    :returns: The configuration (never raises for bad content).
    :raises app.errors.ConfigurationError: If an extra CA path
        (``ADRIANO_EXTRA_CA_CERTS``) cannot be loaded.
    """
    return load_catalog_config(
        settings.config_file,
        env=os.environ,
        registry=default_registry(
            ssl_context=ssl_context_from_settings(settings),
            openers=openers,
        ),
    )


def build_store_provider(settings: Settings) -> CatalogStoreProvider:
    """
    Build the storage provider for the configured database.

    :param settings: Application settings.
    :returns: The provider.
    """
    return PostgresStoreProvider(get_engine(str(settings.database_url)))


def build_polling_service(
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


def log_problems(config: CatalogConfig, namespace: str | None = None) -> None:
    """
    Log the configuration problems (messages are secret-free).

    :param config: Loaded configuration.
    :param namespace: Log only the findings of this namespace's ingest
        (:meth:`~app.catalog_config.CatalogConfig.ingest_problems`)
        instead of every finding.
    """
    problems = (
        config.problems
        if namespace is None
        else config.ingest_problems(namespace)
    )
    for problem in problems:
        level = (
            logging.ERROR
            if problem.severity is Severity.ERROR
            else logging.WARNING
        )
        logger.log(
            level, "catalog config %s: %s", problem.location, problem.message
        )


def _sync(
    provider: CatalogStoreProvider, config: CatalogConfig
) -> CatalogRuntime:
    """
    Sync the registrations of *config* and build the runtime.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :returns: The runtime: the effective configuration if synced, else
        *config* with the reason (``FAILED`` on a database error,
        ``SKIPPED`` if the file was not loaded).
    """
    try:
        effective = sync_registrations(provider, config)
    except SQLAlchemyError as exc:
        logger.warning(
            "source registrations not synced: database error %s",
            type(exc).__name__,
        )
        return CatalogRuntime(config, SyncStatus.FAILED)
    if effective is None:
        return CatalogRuntime(config, SyncStatus.SKIPPED)
    return CatalogRuntime(effective, SyncStatus.SYNCED)


def start_catalog(settings: Settings) -> CatalogState:
    """
    Load the configuration and sync registrations; never fails startup.

    :param settings: Application settings.
    :returns: The state holding the startup runtime.
    """
    config = load_catalog(settings)
    log_problems(config)
    return CatalogState(_sync(build_store_provider(settings), config))


def get_catalog_state(request: Request) -> CatalogState | None:
    """
    FastAPI dependency: the catalog state, if the lifespan ran.

    Only polls and pushes need it, to retry a failed sync; everything
    else reads :func:`get_catalog_runtime`.

    :param request: Current request.
    :returns: The state, or ``None``.
    """
    return getattr(request.app.state, "catalog", None)


def get_catalog_runtime(request: Request) -> CatalogRuntime | None:
    """
    FastAPI dependency: the current runtime, if the lifespan ran.

    FastAPI caches it per request, so every dependency of a request
    sees the same runtime even if a retry replaces it meanwhile.

    :param request: Current request.
    :returns: The runtime state, or ``None``.
    """
    state = get_catalog_state(request)
    return state.runtime if state is not None else None


def get_store_provider(
    settings: Settings = Depends(get_settings),
) -> CatalogStoreProvider:
    """
    FastAPI dependency: the storage provider for the configured database.

    Routers depend on this (never on a concrete store implementation),
    so tests can override it -- or override :func:`app.config.get_settings`
    to point it at the test database, as every other test already does.

    :param settings: Application settings, injected for overriding.
    :returns: The provider.
    """
    return build_store_provider(settings)


def build_session_store_provider(settings: Settings) -> SessionStoreProvider:
    """
    Build the sign-in session storage for the configured database.

    :param settings: Application settings.
    :returns: The provider.
    """
    return PostgresSessionStoreProvider(get_engine(str(settings.database_url)))


def get_session_store_provider(
    settings: Settings = Depends(get_settings),
) -> SessionStoreProvider:
    """
    FastAPI dependency: the sign-in session storage.

    :param settings: Application settings, injected for overriding.
    :returns: The provider.
    """
    return build_session_store_provider(settings)
