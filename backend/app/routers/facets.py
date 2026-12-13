"""
HTTP route for search filter options.

``GET /api/v1/facets`` lists namespaces (with their configured
titles), sources and their projects with record counts, for the search
landing page's namespace/source/project selects.
"""

from fastapi import APIRouter, Depends

from app.auth.deps import require_permission
from app.auth.rbac import Permission
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.schemas.sources import FacetsOut
from app.services import sources_view
from app.storage.port import CatalogStoreProvider

router = APIRouter(
    prefix="/api/v1",
    tags=["facets"],
    dependencies=[Depends(require_permission(Permission.READ))],
)


@router.get("/facets", response_model=FacetsOut)
def get_facets(
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> FacetsOut:
    """
    List namespaces, sources and their projects with record counts.

    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state (namespace titles).
    :returns: The facets.
    """
    namespaces = runtime.config.namespaces if runtime else ()
    titles = {namespace.id: namespace.title for namespace in namespaces}
    with provider.unit_of_work() as store:
        facets = sources_view.get_facets(store, titles)
    return FacetsOut.model_validate(facets)
