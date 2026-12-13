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

These routes answer anonymous callers too (ADR 0028), at the published
level of the public namespaces; a caller who sees no namespace at all
gets 401 when anonymous and 403 when signed in
(:func:`~app.auth.deps.require_visible`). An unknown namespace, and a
record the caller may not see, answer like an unknown record (404
``record_not_found``, same body; an anonymous caller also gets the hint
to sign in, :class:`~app.errors.UnknownOrHiddenError`). Comparing
revisions needs ``read``: the diff route answers 401 to an anonymous
caller and 403 to a signed-in one who sees the namespace only at the
published level, before looking the record up, so neither answer tells
whether it exists; the detail says whether a diff is available
(``diff_available``). Search (``GET /records``) spans every
namespace the caller can see unless filtered with the repeatable
``namespace`` parameter; a hidden namespace in the filter matches
nothing. Every read passes the caller's visibility
(:attr:`app.auth.access.CallerAccess.visibility`) to the services.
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

from app.auth.access import CallerAccess
from app.auth.deps import Caller, get_access, require_visible
from app.catalog_config import PolicyConfig
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.config import Settings, get_settings
from app.domain.approval import PolicyStatus
from app.errors import AuthenticationError, ForbiddenError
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
from app.services.record_detail import DetailContext
from app.services.record_lookup import RecordAddress
from app.storage.port import CatalogStoreProvider, SearchFilters

router = APIRouter(
    prefix="/api/v1",
    tags=["records"],
    dependencies=[Depends(require_visible)],
)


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
    access: CallerAccess = Depends(get_access),
) -> SearchPageOut:
    """
    Search the records the caller can see, with the Phase 1 filters.

    :param params: Free text (titles, bodies, UUIDs, paths; blank or
        omitted matches everything), filters (namespaces, registration,
        project, state, needs approval, record type, draft), order and
        page (see :class:`~app.routers.request_params.SearchParams`).
    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state (each hit's approval
        state follows the policy of its namespace).
    :param access: What the caller may read.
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
            visibility=access.visibility,
        )
    return SearchPageOut.model_validate(page_result)


def _detail(
    address: RecordAddress,
    provider: CatalogStoreProvider,
    runtime: CatalogRuntime | None,
    settings: Settings,
    caller: Caller,
) -> RecordDetailOut:
    """
    Assemble the detail of one row of an ADR.

    :param address: The ADR and the candidate's ref, if any.
    :param provider: Storage provider.
    :param runtime: Startup configuration state.
    :param settings: Application settings.
    :param caller: The caller and their access; nobody decides
        without a session.
    :returns: The detail.
    :raises app.errors.NotFoundError: If the row does not exist or the
        caller may not see it (also for an unknown namespace, with the
        same code and message form).
    """
    principal = caller.principal
    context = DetailContext(
        policy=_policy(runtime, address.adr.namespace),
        now=datetime.datetime.now(datetime.UTC),
        stale_after_minutes=settings.stale_after_minutes,
        namespaces=runtime.config.namespace_ids() if runtime else frozenset(),
        reviewer=None if principal is None else reviewer_from(principal),
        config_sources=runtime.config.sources if runtime else (),
    )
    with provider.unit_of_work() as store:
        detail = record_detail.get_record_detail(
            store, address, context, visibility=caller.access.visibility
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
    caller: Caller = Depends(require_visible),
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
    :param caller: The caller, signed in or anonymous, and their access.
    :returns: The detail.
    :raises app.errors.NotFoundError: If the record does not exist or
        the caller may not see it.
    """
    return _detail(address, provider, runtime, settings, caller)


@router.get(
    "/ns/{namespace}/records/{adr_uuid}/candidates/{ref:path}",
    response_model=RecordDetailOut,
)
def get_candidate(
    address: RecordAddress = Depends(candidate_address),
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
    settings: Settings = Depends(get_settings),
    caller: Caller = Depends(require_visible),
) -> RecordDetailOut:
    """
    Fetch the detail page of the candidate of an ADR read from *ref*.

    :param address: The ADR and the candidate's git ref (path
        parameters; the ref may contain slashes).
    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state.
    :param settings: Application settings (for the stale threshold).
    :param caller: The caller, signed in or anonymous, and their access.
    :returns: The detail.
    :raises app.errors.NotFoundError: If there is no row at *ref* the
        caller may see.
    """
    return _detail(address, provider, runtime, settings, caller)


def _require_comparable(caller: Caller, namespace: str) -> None:
    """
    Refuse a diff to a caller who cannot read the namespace (ADR 0028).

    Runs before the record is looked up, so the answer is the same for
    every UUID of the namespace. A namespace the caller cannot see at
    all passes, and its lookup answers 404 like an unknown one.

    :param caller: The caller and their access.
    :param namespace: The addressed namespace.
    :raises AuthenticationError: If the caller is anonymous (HTTP 401
        ``not_authenticated``).
    :raises ForbiddenError: If the caller sees the namespace only at
        the published level (HTTP 403 ``permission_required``).
    """
    if caller.principal is None:
        raise AuthenticationError(
            "sign in to compare revisions",
            code="not_authenticated",
            token_presented=False,
        )
    if namespace in caller.access.published:
        raise ForbiddenError(
            "the 'read' permission on this namespace is required to "
            "compare revisions; ask an administrator for a role that "
            "grants it",
            code="permission_required",
        )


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
    caller: Caller = Depends(require_visible),
) -> RecordDiffOut:
    """
    Diff two stored snapshots of the record's ADR.

    Needs ``read`` on the namespace (:func:`_require_comparable`). Only
    digests related to the record are accepted (404
    ``unknown_revision`` otherwise); see :mod:`app.services.diff`. A
    record the caller may not see answers like an unknown one.

    :param address: The ADR and the optional ``ref`` query parameter
        (omitted for the published row).
    :param from_digest: Base digest (query ``from``).
    :param to_digest: Target digest (query ``to``).
    :param provider: Storage provider (overridden by tests).
    :param caller: The caller and their access.
    :returns: The diff, or ``base: null`` with ``reason:
        "no_prior_revision"``.
    :raises AuthenticationError: If the caller is anonymous.
    :raises ForbiddenError: If the caller sees the namespace only at
        the published level.
    """
    _require_comparable(caller, address.adr.namespace)
    with provider.unit_of_work() as store:
        diff = diff_record(
            store,
            address,
            from_digest=from_digest,
            to_digest=to_digest,
            visibility=caller.access.visibility,
        )
    return RecordDiffOut.model_validate(diff)
