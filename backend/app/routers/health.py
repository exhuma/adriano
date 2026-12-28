"""
Health-check route used by deployment and container probes.

``GET /healthz`` reports whether the application can reach its database
(``status`` / ``database``; HTTP 503 when unreachable) and whether syncs
are being done: ``runners`` is ``ok``, or ``waiting`` when a sync has been
waiting for a runner for minutes, or ``null`` without a database. A
missing runner never makes the probe fail: restarting the container would
not fix it. ``version`` is the running application version
(``ADRIANO_VERSION``). The route is public and names no space or source.
"""

import datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy.exc import SQLAlchemyError

from app.composition import get_store_provider
from app.config import Settings, get_settings
from app.services.sources_view import is_waiting
from app.storage.port import CatalogStoreProvider

router = APIRouter()


@router.get("/healthz")
def healthz(
    response: Response,
    settings: Settings = Depends(get_settings),
    provider: CatalogStoreProvider = Depends(get_store_provider),
) -> dict[str, str | None]:
    """
    Report whether the application works.

    :param response: Outgoing response, used to set the status code.
    :param settings: Application settings (version).
    :param provider: Storage provider.
    :returns: ``status``, ``database``, ``runners`` and ``version``.
    """
    try:
        with provider.unit_of_work() as store:
            since = store.oldest_waiting_sync()
    except SQLAlchemyError:
        response.status_code = 503
        return {
            "status": "degraded",
            "database": "unavailable",
            "runners": None,
            "version": settings.version,
        }
    waiting = is_waiting(since, datetime.datetime.now(datetime.UTC))
    return {
        "status": "ok",
        "database": "ok",
        "runners": "waiting" if waiting else "ok",
        "version": settings.version,
    }
