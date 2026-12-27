"""
HTTP route for search filter options.

``GET /api/v1/facets`` lists spaces (with their names), sources and their
projects with record counts, for the search landing page's
space/source/project selects. Only spaces the caller can see are counted
and listed; anonymous callers see the
public ones (ADR 0028).
"""

from fastapi import APIRouter, Depends

from app.auth.access import CallerAccess
from app.auth.deps import get_access, require_visible
from app.composition import get_store_provider
from app.schemas.sources import FacetsOut
from app.services import sources_view
from app.storage.port import CatalogStoreProvider

router = APIRouter(
    prefix="/api/v1",
    tags=["facets"],
    dependencies=[Depends(require_visible)],
)


@router.get("/facets", response_model=FacetsOut)
def get_facets(
    provider: CatalogStoreProvider = Depends(get_store_provider),
    access: CallerAccess = Depends(get_access),
) -> FacetsOut:
    """
    List spaces, sources and their projects with record counts.

    :param provider: Storage provider (overridden by tests).
    :param access: What the caller may see.
    :returns: The facets of the spaces the caller can see.
    """
    with provider.unit_of_work() as store:
        facets = sources_view.get_facets(
            store,
            {space.slug: space.name for space in access.spaces},
            visibility=access.visibility,
        )
    return FacetsOut.model_validate(facets)
