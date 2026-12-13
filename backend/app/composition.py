"""
Composition root: wires settings, configuration, storage and services.

This is the only module that names concrete implementations (the
PostgreSQL store, the default source type registry) and the only place
that hands the process environment to the configuration loader, which
resolves secrets referenced by env var **name** in ``catalog.yaml``.
Both the FastAPI lifespan (:mod:`app.main`) and the CLI
(:mod:`app.cli`) build their object graph here.

:class:`CatalogRuntime` is the startup state kept on ``app.state`` and
read by routes through :func:`get_catalog_runtime`. The registration
sync runs once, at startup: when it fails or is skipped, polls and
pushes are refused (:meth:`CatalogRuntime.intake_config`) until a
restart syncs again. Read routes get their storage provider through the
:func:`get_store_provider` dependency, which tests override with a
provider bound to the test database, exactly like
:func:`app.config.get_settings`.

Public API: :class:`SyncStatus`, :class:`CatalogRuntime`,
:func:`load_catalog`, :func:`build_store_provider`,
:func:`build_polling_service`, :func:`start_catalog`,
:func:`log_problems`, :func:`get_catalog_runtime`,
:func:`get_store_provider`, :func:`build_session_store_provider`,
:func:`get_session_store_provider`.
"""

import logging
import os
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
from app.services.registrations import sync_registrations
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
        "restart Adriano once the database is reachable",
    ),
    SyncStatus.SKIPPED: (
        "the catalog file could not be loaded at startup",
        "fix the catalog file (adriano check-config) and restart Adriano",
    ),
}


@dataclass(frozen=True, slots=True)
class CatalogRuntime:
    """
    Startup state of the catalog.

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
            skipped (code ``registrations_not_synced``); only a restart
            syncs again.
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


def load_catalog(settings: Settings) -> CatalogConfig:
    """
    Load ``catalog.yaml`` with the default source types.

    Network sources use the shared outbound TLS context
    (:func:`app.tls.ssl_context_from_settings`).

    :param settings: Application settings.
    :returns: The configuration (never raises for bad content).
    :raises app.errors.ConfigurationError: If an extra CA path
        (``ADRIANO_EXTRA_CA_CERTS``) cannot be loaded.
    """
    return load_catalog_config(
        settings.config_file,
        env=os.environ,
        registry=default_registry(
            ssl_context=ssl_context_from_settings(settings)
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
    provider: CatalogStoreProvider, config: CatalogConfig
) -> PollingService:
    """
    Build the polling service.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :returns: The service.
    """
    return PollingService(provider, config.sources)


def log_problems(config: CatalogConfig) -> None:
    """
    Log every configuration problem (messages are secret-free).

    :param config: Loaded configuration.
    """
    for problem in config.problems:
        level = (
            logging.ERROR
            if problem.severity is Severity.ERROR
            else logging.WARNING
        )
        logger.log(
            level, "catalog config %s: %s", problem.location, problem.message
        )


def start_catalog(settings: Settings) -> CatalogRuntime:
    """
    Load the configuration and sync registrations; never fails startup.

    :param settings: Application settings.
    :returns: The runtime state.
    """
    config = load_catalog(settings)
    log_problems(config)
    try:
        effective = sync_registrations(build_store_provider(settings), config)
    except SQLAlchemyError as exc:
        logger.warning(
            "source registrations not synced: database error %s",
            type(exc).__name__,
        )
        return CatalogRuntime(config, SyncStatus.FAILED)
    if effective is None:
        return CatalogRuntime(config, SyncStatus.SKIPPED)
    return CatalogRuntime(effective, SyncStatus.SYNCED)


def get_catalog_runtime(request: Request) -> CatalogRuntime | None:
    """
    FastAPI dependency: the startup state, if the lifespan ran.

    :param request: Current request.
    :returns: The runtime state, or ``None``.
    """
    return getattr(request.app.state, "catalog", None)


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
