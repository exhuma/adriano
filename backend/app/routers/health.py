"""Health-check route used by deployment and container probes.

``GET /healthz`` reports whether the application can reach its
database (``status`` / ``database``; HTTP 503 when unreachable) plus the
configuration state loaded at startup: ``config`` (file ``ok``,
``missing`` or ``invalid``), ``namespaces`` (the number of configured
namespaces), ``policies`` (``problems`` when some namespace has no
configured approval policy, else ``ok``) and ``registrations`` (sync
``synced``, ``skipped`` or ``failed``; a failed startup sync turns
``synced`` when a push retries it). ``auth`` reports the
configured token validators (``oidc``, ``dev``, ``oidc+dev`` or
``unconfigured``; with ``unconfigured`` every protected route answers
503).
``runners`` sums up the namespaces' ingest runners
(:func:`app.services.poll_jobs.runners_health`): ``ok`` when every
namespace with a pollable registration has a live runner (also when
none needs one), ``none`` when none of them has one, ``stale``
otherwise, and ``null`` when it cannot be computed (the catalog file
was not loaded, or the database could not be read).
``version`` is the running application version (``ADRIANO_VERSION``).
Configuration problems and missing runners never make the probe fail:
restarting the container would not fix them. The route is public and
reports no secrets, no record data and no namespace or policy ids.
"""

import logging

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.status import auth_status
from app.catalog_config import CatalogConfig, ConfigFileStatus
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.config import Settings, get_settings
from app.database import get_db
from app.services import poll_jobs
from app.storage.port import CatalogStoreProvider

logger = logging.getLogger(__name__)

router = APIRouter()

_UNKNOWN = "unknown"

type _Health = dict[str, str | int | None]


def _policies_status(config: CatalogConfig) -> str:
    """
    Summarise the approval policies of the namespaces.

    :param config: The loaded configuration.
    :returns: ``problems`` when some namespace has no configured
        policy, else ``ok``.
    """
    missing = any(p is None for p in config.policies().values())
    return "problems" if missing else "ok"


def _config_status(runtime: CatalogRuntime | None) -> _Health:
    """
    Summarise the startup configuration state.

    :param runtime: Startup state, ``None`` if the lifespan did not run.
    :returns: ``config``, ``namespaces``, ``policies`` and
        ``registrations`` keys.
    """
    if runtime is None:
        return {
            "config": _UNKNOWN,
            "namespaces": _UNKNOWN,
            "policies": _UNKNOWN,
            "registrations": _UNKNOWN,
        }
    return {
        "config": runtime.config.file_status.value,
        "namespaces": len(runtime.config.namespaces),
        "policies": _policies_status(runtime.config),
        "registrations": runtime.sync.value,
    }


def _runners_status(
    runtime: CatalogRuntime | None, provider: CatalogStoreProvider
) -> str | None:
    """
    Sum up the namespaces' ingest runners.

    :param runtime: Startup state, ``None`` if the lifespan did not run.
    :param provider: Storage provider.
    :returns: ``ok``, ``stale`` or ``none``, or ``None`` when the
        catalog file was not loaded or the runners could not be read.
    """
    if runtime is None:
        return None
    if runtime.config.file_status is not ConfigFileStatus.OK:
        return None
    try:
        return poll_jobs.runners_health(provider, runtime.config).value
    except SQLAlchemyError as exc:
        logger.warning(
            "runners not read: database error %s", type(exc).__name__
        )
        return None


def _database_reachable(db: Session) -> bool:
    """
    Tell whether the database answers.

    :param db: Request-scoped database session.
    :returns: ``True`` if ``SELECT 1`` succeeded.
    """
    try:
        db.execute(text("SELECT 1"))
    except OperationalError:
        return False
    return True


@router.get("/healthz")
def healthz(
    response: Response,
    db: Session = Depends(get_db),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
    settings: Settings = Depends(get_settings),
    provider: CatalogStoreProvider = Depends(get_store_provider),
) -> _Health:
    """Report application, database and configuration health.

    Returns HTTP 200 with ``status: ok`` when the database is
    reachable, or HTTP 503 with ``status: degraded`` otherwise. The
    ``config``, ``namespaces``, ``policies`` and ``registrations`` keys
    report the configuration loaded at startup; ``runners`` the
    namespaces' ingest runners, read only while the database is
    reachable.

    :param response: Outgoing response, used to set the status code.
    :param db: Request-scoped database session.
    :param runtime: Startup state of the catalog.
    :param settings: Application settings (auth status).
    :param provider: Storage provider (runner rows).
    :returns: A mapping with ``status``, ``database``, ``config``,
        ``namespaces``, ``policies``, ``registrations``, ``runners``,
        ``auth`` and ``version`` keys.
    """
    reachable = _database_reachable(db)
    details = _config_status(runtime)
    details["runners"] = (
        _runners_status(runtime, provider) if reachable else None
    )
    details["auth"] = auth_status(settings).value
    details["version"] = settings.version
    if not reachable:
        response.status_code = 503
        return {"status": "degraded", "database": "unavailable", **details}
    return {"status": "ok", "database": "ok", **details}
