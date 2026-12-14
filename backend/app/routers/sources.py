"""
HTTP routes for source registration status and operator polls.

Every route here is session-only: an anonymous caller gets 401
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

``POST /api/v1/sources/poll`` (``operate`` on some namespace) polls the
registrations of the namespaces the caller operates; ``POST
/api/v1/sources/{id}/poll`` needs ``operate`` on the registration's
namespace. Both validate the request, then run the polling service in
a background worker thread and answer **202** with the accepted
registration ids. Unknown id, or one in a namespace the caller can
neither read nor operate: 404 (same body); read only: 403; disabled or
push-only registration (or nothing pollable at all): 409; registrations
not synced: 503 ``registrations_not_synced``, for every id, after a
due retry of a failed sync (see
:meth:`app.composition.CatalogState.intake_config`). Progress is
visible through ``GET /api/v1/sources``. See
:mod:`app.services.poll_trigger`.
"""

import datetime

from fastapi import APIRouter, BackgroundTasks, Depends

from app.auth.deps import SignedInCaller, require_any, require_session
from app.catalog_config import CatalogConfig
from app.composition import (
    CatalogRuntime,
    CatalogState,
    build_polling_service,
    get_catalog_runtime,
    get_catalog_state,
    get_store_provider,
)
from app.config import Settings, get_settings
from app.config_access import Permission
from app.domain.approval import principal as principal_key
from app.domain.frontmatter import JsonValue
from app.errors import ConfigurationError
from app.schemas.auth import PollAcceptedOut
from app.schemas.sources import SourceOut
from app.services import sources_view
from app.services.poll_trigger import run_polls, select_poll_targets
from app.storage.port import CatalogStoreProvider

router = APIRouter(prefix="/api/v1", tags=["sources"])

_read_or_operate = require_any(Permission.READ, Permission.OPERATE)
_operate = require_any(Permission.OPERATE)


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


def _config(
    catalog: CatalogState | None, provider: CatalogStoreProvider
) -> CatalogConfig:
    """
    Return the configuration polls may act on.

    :param catalog: Catalog state (retries a failed sync).
    :param provider: Storage provider.
    :returns: The effective configuration.
    :raises ConfigurationError: If the lifespan did not run.
    :raises app.errors.RegistrationsNotSyncedError: If the
        registrations are not synced.
    """
    if catalog is None:
        raise ConfigurationError("catalog configuration is not loaded")
    return catalog.intake_config(provider)


def _accept(
    source_id: str | None,
    caller: SignedInCaller,
    catalog: CatalogState | None,
    provider: CatalogStoreProvider,
    background: BackgroundTasks,
) -> PollAcceptedOut:
    """
    Validate a poll request and schedule it in the background.

    :param source_id: One registration, or ``None`` for all.
    :param caller: The operator.
    :param catalog: Catalog state.
    :param provider: Storage provider.
    :param background: Background task queue of the response.
    :returns: The accepted ids.
    """
    config = _config(catalog, provider)
    targets = select_poll_targets(config, source_id, caller.access)
    trigger: JsonValue = {
        "trigger": "api",
        "principal": principal_key(
            caller.principal.issuer, caller.principal.subject
        ),
    }
    service = build_polling_service(provider, config)
    background.add_task(run_polls, service, targets, trigger)
    return PollAcceptedOut(
        accepted=targets,
        message=(
            f"poll started for {len(targets)} registration(s); "
            f"see GET /api/v1/sources for the outcome"
        ),
    )


@router.post("/sources/poll", status_code=202, response_model=PollAcceptedOut)
def poll_all_sources(
    background: BackgroundTasks,
    caller: SignedInCaller = Depends(_operate),
    catalog: CatalogState | None = Depends(get_catalog_state),
    provider: CatalogStoreProvider = Depends(get_store_provider),
) -> PollAcceptedOut:
    """
    Poll every pollable registration in the background.

    :param background: Background task queue.
    :param caller: The operator (``operate`` on some namespace).
    :param catalog: Catalog state.
    :param provider: Storage provider (overridden by tests).
    :returns: The accepted ids (HTTP 202).
    :raises app.errors.ConflictError: If nothing the caller operates is
        pollable.
    """
    return _accept(None, caller, catalog, provider, background)


@router.post(
    "/sources/{source_id}/poll",
    status_code=202,
    response_model=PollAcceptedOut,
)
def poll_one_source(
    source_id: str,
    background: BackgroundTasks,
    caller: SignedInCaller = Depends(require_session),
    catalog: CatalogState | None = Depends(get_catalog_state),
    provider: CatalogStoreProvider = Depends(get_store_provider),
) -> PollAcceptedOut:
    """
    Poll one registration in the background.

    Not guarded by :func:`~app.auth.deps.require_any`: whether the
    caller may poll depends on the registration's namespace, and a
    caller without any grant on it gets the same 404 as for an unknown
    id.

    :param source_id: Registration id.
    :param background: Background task queue.
    :param caller: The signed-in caller and their access.
    :param catalog: Catalog state.
    :param provider: Storage provider (overridden by tests).
    :returns: The accepted id (HTTP 202).
    :raises app.errors.UnknownOrHiddenError: If the id is not
        configured, or the caller can neither read nor operate its
        namespace.
    :raises app.errors.ForbiddenError: If the caller can only read its
        namespace.
    :raises app.errors.ConflictError: If it cannot be polled.
    """
    return _accept(source_id, caller, catalog, provider, background)
