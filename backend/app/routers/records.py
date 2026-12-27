"""
HTTP routes for searching and viewing catalog records.

**Addressing.** An ADR is its space and authored UUID; the UUID is
unique only within the space. Every route addressing an ADR lives
under ``/spaces/{space}/records/{uuid}``:

- ``GET /spaces/{space}/records/{uuid}``: the ADR's published row, or,
  without one, its most recently updated candidate;
- ``GET /spaces/{space}/records/{uuid}/candidates/{ref}``: the
  candidate read from *ref* (also the published row when it was read
  from that ref). A ref is a git ref and may contain slashes
  (``feature/x``), so it is matched with a ``path`` converter, which
  must be the last segment of the URL; clients percent-encode nothing
  but ``%`` and ``?``/``#``;
- ``GET /spaces/{space}/records/{uuid}/diff`` and
  ``POST /spaces/{space}/records/{uuid}/decisions`` cannot end in a
  ref, so they take it as the optional ``ref`` query parameter instead
  (omitted: the same row as the first route).

These routes answer anonymous callers too (ADR 0028), at the published
level of the public spaces; a caller who sees no space at all
gets 401 when anonymous and 403 when signed in
(:func:`~app.auth.deps.require_visible`). An unknown space, and a
record the caller may not see, answer like an unknown record (404
``record_not_found``, same body; an anonymous caller also gets the hint
to sign in, :class:`~app.errors.UnknownOrHiddenError`). Comparing
revisions needs ``read``: the diff route answers 401 to an anonymous
caller and 403 to a signed-in one who sees the space only at the
published level, before looking the record up, so neither answer tells
whether it exists (:func:`~app.auth.deps.require_comparable`); the
detail says whether a diff is available (``diff_available``): exactly
when the caller reads the space fully, which is where
:meth:`~app.auth.access.CallerAccess.can_read` holds. Search
(``GET /records``) spans every
space the caller can see unless filtered with the repeatable
``space`` parameter; a hidden space in the filter matches
nothing. Every read passes the caller's visibility
(:attr:`app.auth.access.CallerAccess.visibility`) to the services.
The address and query parameters are declared in
:mod:`app.routers.request_params`.

Thin: query-parameter validation and status codes only; all assembly
logic lives in :mod:`app.services.search` and
:mod:`app.services.record_detail`. These routes only use the
storage provider (:func:`app.composition.get_store_provider`), never a
source, so normal browse/search requests make no source calls (see
``docs/developer/decisions/0004-reads-from-local-index.rst``).
"""

import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.auth.access import CallerAccess
from app.auth.deps import (
    Caller,
    get_access,
    require_comparable,
    require_visible,
)
from app.composition import get_store_provider
from app.routers.decisions import reviewer_from
from app.routers.request_params import (
    SearchParams,
    adr_address,
    candidate_address,
    ref_address,
    spaces,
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


@router.get("/records", response_model=SearchPageOut)
def list_records(
    params: Annotated[SearchParams, Query()],
    provider: CatalogStoreProvider = Depends(get_store_provider),
    access: CallerAccess = Depends(get_access),
) -> SearchPageOut:
    """
    Search the records the caller can see, with filters.

    :param params: Free text (titles, bodies, UUIDs, paths; blank or
        omitted matches everything), filters (spaces, source,
        project, state, needs approval, record type, draft), order and
        page (see :class:`~app.routers.request_params.SearchParams`).
    :param provider: Storage provider (overridden by tests).
    :param access: What the caller may read.
    :returns: The page.
    """
    request = search.SearchRequest(
        query=params.q,
        filters=SearchFilters(
            spaces=spaces(params.space),
            source_id=params.source_id,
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
            policies=access.policies,
            visibility=access.visibility,
        )
    return SearchPageOut.model_validate(page_result)


def _detail(
    address: RecordAddress,
    provider: CatalogStoreProvider,
    caller: Caller,
) -> RecordDetailOut:
    """
    Assemble the detail of one row of an ADR.

    :param address: The ADR and the candidate's ref, if any.
    :param provider: Storage provider.
    :param caller: The caller and their access; only a signed-in person
        decides, and only a reader compares revisions.
    :returns: The detail.
    :raises app.errors.NotFoundError: If the row does not exist or the
        caller may not see it (also for an unknown space, with the
        same code and message form).
    """
    space = address.adr.space
    access = caller.access
    reviewer = None
    if caller.decider is not None:
        reviewer = reviewer_from(caller.decider, access.reviewer(space))
    context = DetailContext(
        policy=access.policy(space),
        now=datetime.datetime.now(datetime.UTC),
        spaces=access.existing,
        reviewer=reviewer,
    )
    with provider.unit_of_work() as store:
        detail = record_detail.get_record_detail(
            store, address, context, visibility=access.visibility
        )
    return RecordDetailOut.model_validate(detail)


@router.get(
    "/spaces/{space}/records/{adr_uuid}", response_model=RecordDetailOut
)
def get_record(
    address: RecordAddress = Depends(adr_address),
    provider: CatalogStoreProvider = Depends(get_store_provider),
    caller: Caller = Depends(require_visible),
) -> RecordDetailOut:
    """
    Fetch an ADR's detail page.

    Shows the published row, else the newest candidate.

    ``approval.can_decide`` (and the blocked reason) is evaluated for
    the caller.

    :param address: The ADR (space and UUID path parameters).
    :param provider: Storage provider (overridden by tests).
    :param caller: The caller, signed in or anonymous, and their access.
    :returns: The detail.
    :raises app.errors.NotFoundError: If the record does not exist or
        the caller may not see it.
    """
    return _detail(address, provider, caller)


@router.get(
    "/spaces/{space}/records/{adr_uuid}/candidates/{ref:path}",
    response_model=RecordDetailOut,
)
def get_candidate(
    address: RecordAddress = Depends(candidate_address),
    provider: CatalogStoreProvider = Depends(get_store_provider),
    caller: Caller = Depends(require_visible),
) -> RecordDetailOut:
    """
    Fetch the detail page of the candidate of an ADR read from *ref*.

    :param address: The ADR and the candidate's git ref (path
        parameters; the ref may contain slashes).
    :param provider: Storage provider (overridden by tests).
    :param caller: The caller, signed in or anonymous, and their access.
    :returns: The detail.
    :raises app.errors.NotFoundError: If there is no row at *ref* the
        caller may see.
    """
    return _detail(address, provider, caller)


@router.get(
    "/spaces/{space}/records/{adr_uuid}/diff", response_model=RecordDiffOut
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
    caller: Caller = Depends(require_comparable),
) -> RecordDiffOut:
    """
    Diff two stored snapshots of the record's ADR.

    Needs ``read`` on the space
    (:func:`~app.auth.deps.require_comparable`), and reads with
    :attr:`~app.auth.access.CallerAccess.read_visibility`. Only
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
    """
    with provider.unit_of_work() as store:
        diff = diff_record(
            store,
            address,
            from_digest=from_digest,
            to_digest=to_digest,
            visibility=caller.access.read_visibility,
        )
    return RecordDiffOut.model_validate(diff)
