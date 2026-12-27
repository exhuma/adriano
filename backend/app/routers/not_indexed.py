"""
HTTP routes of the not-indexed list (documents intake cannot index).

Both routes are session-only (401 for an anonymous caller) and need
``read`` (:func:`~app.auth.deps.require_any`); they show only entries
of namespaces the caller can read, never those of a public namespace
seen at the published level. A hidden entry answers like a missing
one. The list is read-only: entries are cleared only by intake, never
by hand.

- ``GET /not-indexed``: a page, newest ``last_seen_at`` first,
  filterable by ``namespace`` (repeatable), ``source_id``,
  ``project``, ``reason`` (an issue code) and ``origin`` (``poll`` or
  ``push``). Every entry names the namespace of its registration.
- ``GET /not-indexed/entry``: one entry with its rejected content. A
  location is ``(source_id, project, path, ref)`` and project, path
  and ref contain slashes, so the location is passed as four required
  query parameters (not as path segments); the namespace follows from
  the registration.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.auth.access import CallerAccess
from app.auth.deps import get_access, require_any
from app.composition import get_store_provider
from app.config_access import Permission
from app.errors import UnknownOrHiddenError
from app.routers.request_params import (
    NotIndexedLocationParams,
    NotIndexedParams,
    namespaces,
)
from app.schemas.not_indexed import NotIndexedDetailOut, NotIndexedPageOut
from app.services import not_indexed_view
from app.storage.port import CatalogStoreProvider, NotIndexedFilters

router = APIRouter(
    prefix="/api/v1",
    tags=["not-indexed"],
    dependencies=[Depends(require_any([Permission.READ]))],
)


@router.get("/not-indexed", response_model=NotIndexedPageOut)
def list_not_indexed(
    params: Annotated[NotIndexedParams, Query()],
    provider: CatalogStoreProvider = Depends(get_store_provider),
    access: CallerAccess = Depends(get_access),
) -> NotIndexedPageOut:
    """
    List the documents intake could not index, newest first.

    :param params: Filters (namespaces, registration, project, reason
        code, intake) and page (see
        :class:`~app.routers.request_params.NotIndexedParams`).
    :param provider: Storage provider (overridden by tests).
    :param access: What the caller may read.
    :returns: The page of entries the caller may see.
    """
    filters = NotIndexedFilters(
        namespaces=namespaces(params.namespace),
        source_id=params.source_id,
        project=params.project,
        reason=params.reason,
        origin=params.origin,
    )
    with provider.unit_of_work() as store:
        result = not_indexed_view.list_not_indexed(
            store,
            filters,
            params.page,
            params.page_size,
            visibility=access.visibility,
        )
    return NotIndexedPageOut.model_validate(result)


@router.get("/not-indexed/entry", response_model=NotIndexedDetailOut)
def get_not_indexed_entry(
    location: Annotated[NotIndexedLocationParams, Query()],
    provider: CatalogStoreProvider = Depends(get_store_provider),
    access: CallerAccess = Depends(get_access),
) -> NotIndexedDetailOut:
    """
    Fetch one entry with the content intake rejected.

    :param location: Registration id, project path, file path and ref
        of the location.
    :param provider: Storage provider (overridden by tests).
    :param access: What the caller may read.
    :returns: The entry; ``content`` is ``null`` when it could not be
        read.
    :raises app.errors.UnknownOrHiddenError: If the location has no
        entry the caller may see (it may have been cleared since the
        list was read).
    """
    with provider.unit_of_work() as store:
        detail = not_indexed_view.get_not_indexed_detail(
            store, location.key(), visibility=access.visibility
        )
    if detail is None:
        raise UnknownOrHiddenError(
            "no not-indexed entry at this location",
            code="not_indexed_not_found",
        )
    return NotIndexedDetailOut.model_validate(detail)
