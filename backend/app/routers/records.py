"""
HTTP routes for searching and viewing catalog records.

**Addressing.** An ADR is its namespace and authored UUID; the UUID is
unique only within the namespace. Every route addressing an ADR lives
under ``/ns/{namespace}/records/{uuid}``:

- ``GET /ns/{namespace}/records/{uuid}``: the ADR's published row, or,
  without one, its most recently updated candidate;
- ``GET /ns/{namespace}/records/{uuid}/candidates/{ref}``: the
  candidate read from *ref* (also the published row when it was read
  from that ref). A ref is a git ref and may contain slashes
  (``feature/x``), so it is matched with a ``path`` converter, which
  must be the last segment of the URL; clients percent-encode nothing
  but ``%`` and ``?``/``#``;
- ``GET /ns/{namespace}/records/{uuid}/diff`` and
  ``POST /ns/{namespace}/records/{uuid}/decisions`` cannot end in a
  ref, so they take it as the optional ``ref`` query parameter instead
  (omitted: the same row as the first route).

An unknown namespace answers like an unknown record (404
``record_not_found``, same body). Search (``GET /records``) spans every
namespace unless filtered with the repeatable ``namespace`` parameter.
The address and query parameters are declared in
:mod:`app.routers.request_params`.

Thin: query-parameter validation and status codes only; all assembly
logic lives in :mod:`app.services.search` and
:mod:`app.services.record_detail`. These routes only use the
storage provider (:func:`app.composition.get_store_provider`) and the
catalog configuration loaded at startup
(:func:`app.composition.get_catalog_runtime`) -- never a source
adapter, so normal browse/search requests make no source calls (see
``docs/developer/decisions/0004-reads-from-local-index.rst``).
"""

import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.auth.deps import Principal, require_permission
from app.auth.rbac import Permission
from app.catalog_config import PolicyConfig
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.config import Settings, get_settings
from app.domain.approval import PolicyStatus
from app.errors import NotFoundError
from app.routers.decisions import reviewer_from
from app.routers.request_params import (
    SearchParams,
    adr_address,
    candidate_address,
    namespaces,
    ref_address,
)
from app.schemas.records import RecordDetailOut, RecordDiffOut, SearchPageOut
from app.services import record_detail, search
from app.services.diff import diff_record
from app.services.record_lookup import RecordAddress
from app.storage.port import CatalogStoreProvider, SearchFilters

router = APIRouter(
    prefix="/api/v1",
    tags=["records"],
    dependencies=[Depends(require_permission(Permission.READ))],
)

_read = require_permission(Permission.READ)


def _policy(runtime: CatalogRuntime | None, namespace: str) -> PolicyConfig:
    """
    Read the approval policy of a namespace from the runtime.

    :param runtime: Startup state; ``None`` only when the application
        lifespan did not run (not possible for a real request).
    :param namespace: Namespace id.
    :returns: The namespace's policy, or why it has none.
    """
    if runtime is None:
        return PolicyConfig(PolicyStatus.MISSING)
    return runtime.config.policy_config_for(namespace)


@router.get("/records", response_model=SearchPageOut)
def list_records(
    params: Annotated[SearchParams, Query()],
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> SearchPageOut:
    """
    Search the catalog with the Phase 1 filters.

    :param params: Free text (titles, bodies, UUIDs, paths; blank or
        omitted matches everything), filters (namespaces, registration,
        project, state, needs approval, record type, draft), order and
        page (see :class:`~app.routers.request_params.SearchParams`).
    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state (each hit's approval
        state follows the policy of its namespace).
    :returns: The page.
    """
    request = search.SearchRequest(
        query=params.q,
        filters=SearchFilters(
            namespaces=namespaces(params.namespace),
            source_id=params.source,
            project=params.project,
            kind=params.state,
            needs_approval=params.needs_approval,
            record_kind=params.record_type.record_kind,
            draft=params.draft,
        ),
        page=params.page,
        page_size=params.page_size,
        sort=params.sort,
    )
    with provider.unit_of_work() as store:
        page_result = search.search_records(
            store,
            request,
            policies=runtime.config.policies() if runtime else {},
        )
    return SearchPageOut.model_validate(page_result)


def _detail(
    address: RecordAddress,
    provider: CatalogStoreProvider,
    runtime: CatalogRuntime | None,
    settings: Settings,
    principal: Principal,
) -> RecordDetailOut:
    """
    Assemble the detail of one row of an ADR.

    :param address: The ADR and the candidate's ref, if any.
    :param provider: Storage provider.
    :param runtime: Startup configuration state.
    :param settings: Application settings.
    :param principal: The authenticated caller.
    :returns: The detail.
    :raises app.errors.NotFoundError: If the row does not exist (also
        for an unknown namespace, with the same code and message form).
    """
    policy = _policy(runtime, address.adr.namespace)
    with provider.unit_of_work() as store:
        detail = record_detail.get_record_detail(
            store,
            address,
            policy=policy,
            now=datetime.datetime.now(datetime.UTC),
            stale_after_minutes=settings.stale_after_minutes,
            reviewer=reviewer_from(principal),
            config_sources=runtime.config.sources if runtime else (),
        )
    if detail is None:
        where = f" at ref {address.ref!r}" if address.ref is not None else ""
        raise NotFoundError(
            f"record {address.adr}{where} not found",
            code="record_not_found",
        )
    return RecordDetailOut.model_validate(detail)


@router.get(
    "/ns/{namespace}/records/{adr_uuid}", response_model=RecordDetailOut
)
def get_record(
    address: RecordAddress = Depends(adr_address),
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
    settings: Settings = Depends(get_settings),
    principal: Principal = Depends(_read),
) -> RecordDetailOut:
    """
    Fetch an ADR's detail page.

    Shows the published row, else the newest candidate.

    ``approval.can_decide`` (and the blocked reason) is evaluated for
    the caller.

    :param address: The ADR (namespace and UUID path parameters).
    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state.
    :param settings: Application settings (for the stale threshold).
    :param principal: The authenticated caller.
    :returns: The detail.
    :raises app.errors.NotFoundError: If the record does not exist.
    """
    return _detail(address, provider, runtime, settings, principal)


@router.get(
    "/ns/{namespace}/records/{adr_uuid}/candidates/{ref:path}",
    response_model=RecordDetailOut,
)
def get_candidate(
    address: RecordAddress = Depends(candidate_address),
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
    settings: Settings = Depends(get_settings),
    principal: Principal = Depends(_read),
) -> RecordDetailOut:
    """
    Fetch the detail page of the candidate of an ADR read from *ref*.

    :param address: The ADR and the candidate's git ref (path
        parameters; the ref may contain slashes).
    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state.
    :param settings: Application settings (for the stale threshold).
    :param principal: The authenticated caller.
    :returns: The detail.
    :raises app.errors.NotFoundError: If there is no row at *ref*.
    """
    return _detail(address, provider, runtime, settings, principal)


@router.get(
    "/ns/{namespace}/records/{adr_uuid}/diff", response_model=RecordDiffOut
)
def get_record_diff(
    address: RecordAddress = Depends(ref_address),
    from_digest: str | None = Query(
        default=None,
        alias="from",
        max_length=200,
        description="Base digest; default: last decided snapshot, else "
        "the previous revision.",
    ),
    to_digest: str | None = Query(
        default=None,
        alias="to",
        max_length=200,
        description="Target digest; default: the current digest.",
    ),
    provider: CatalogStoreProvider = Depends(get_store_provider),
) -> RecordDiffOut:
    """
    Diff two stored snapshots of the record's ADR.

    Only digests related to the record are accepted (404
    ``unknown_revision`` otherwise); see :mod:`app.services.diff`.

    :param address: The ADR and the optional ``ref`` query parameter
        (omitted for the published row).
    :param from_digest: Base digest (query ``from``).
    :param to_digest: Target digest (query ``to``).
    :param provider: Storage provider (overridden by tests).
    :returns: The diff, or ``base: null`` with ``reason:
        "no_prior_revision"``.
    """
    with provider.unit_of_work() as store:
        diff = diff_record(
            store, address, from_digest=from_digest, to_digest=to_digest
        )
    return RecordDiffOut.model_validate(diff)
