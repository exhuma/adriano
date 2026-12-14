"""
HTTP route for source registration status.

The route is session-only: an anonymous caller gets 401
``not_authenticated`` before anything else
(:func:`~app.auth.deps.require_session`), and the published level of a
public namespace shows none of its registrations.

``GET /api/v1/sources`` (``read`` or ``operate`` on some namespace)
reports the configuration, freshness and Not indexed count of the
registrations of every namespace the caller can read or operate
(:attr:`app.auth.access.CallerAccess.sources_visibility`); error
details only for the namespaces the caller operates (see
:func:`app.services.sources_view.list_sources`). The ``stale`` flag
uses ``ADRIANO_STALE_AFTER_MINUTES`` (see
:func:`app.services.sources_view.is_stale`).

The web never polls: "Poll now" asks the namespace's ingest runner
through a poll job (:mod:`app.routers.poll_jobs`).
"""

import datetime

from fastapi import APIRouter, Depends

from app.auth.deps import SignedInCaller, require_any
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.config import Settings, get_settings
from app.config_access import Permission
from app.schemas.sources import SourceOut
from app.services import sources_view
from app.storage.port import CatalogStoreProvider

router = APIRouter(prefix="/api/v1", tags=["sources"])

_read_or_operate = require_any(Permission.READ, Permission.OPERATE)


@router.get("/sources", response_model=list[SourceOut])
def list_sources(
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
    settings: Settings = Depends(get_settings),
    caller: SignedInCaller = Depends(_read_or_operate),
) -> list[SourceOut]:
    """
    List the stored source registrations the caller may see.

    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state.
    :param settings: Application settings (for the stale threshold).
    :param caller: The caller, with ``read`` or ``operate`` somewhere.
    :returns: One entry per visible registration, ordered by id.
    """
    context = sources_view.SourcesContext(
        config_sources=runtime.config.sources if runtime is not None else (),
        now=datetime.datetime.now(datetime.UTC),
        stale_after_minutes=settings.stale_after_minutes,
    )
    with provider.unit_of_work() as store:
        summaries = sources_view.list_sources(
            store,
            context,
            visibility=caller.access.sources_visibility,
            operated=caller.access.operate,
        )
    return [SourceOut.model_validate(summary) for summary in summaries]
