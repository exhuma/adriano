"""
``POST /api/v1/ns/{namespace}/records/{uuid}/decisions``: decide content.

Session-only (401 for an anonymous caller), and needs ``read`` on the
ADR's namespace: the published level of a public namespace never
decides. Reviewing itself is decided by the approval policy of the
ADR's namespace, not by a permission. All checks and error codes live
in :mod:`app.services.decisions`. A candidate is decided by
its ``ref`` query parameter (a ref may contain slashes and cannot end
a path that continues with ``/decisions``); the response is the stored,
append-only event (201) with server-set id and timestamp. An unknown
namespace, and a record the caller cannot read, answer like an unknown
record (404 ``record_not_found``).
"""

from typing import Any

from fastapi import APIRouter, Depends

from app.auth.claims import Principal
from app.auth.deps import SignedInCaller, require_any
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_store_provider,
)
from app.config_access import Permission
from app.routers.request_params import ref_address
from app.schemas.approval import DecisionIn
from app.schemas.records import DecisionSummaryOut
from app.services.approval_view import decision_summary
from app.services.decisions import DecisionRequest, Reviewer, record_decision
from app.services.record_lookup import RecordAddress
from app.storage.port import CatalogStoreProvider

router = APIRouter(prefix="/api/v1", tags=["decisions"])

_read = require_any(Permission.READ)

_ERROR = {"description": "Error body `{detail, code, hint}`."}
_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: _ERROR,
    404: _ERROR,
    409: _ERROR,
}


def reviewer_from(principal: Principal) -> Reviewer:
    """
    Describe an authenticated caller as a (potential) reviewer.

    :param principal: The authenticated caller.
    :returns: The reviewer value used by the services.
    """
    return Reviewer(
        issuer=principal.issuer,
        subject=principal.subject,
        display=principal.display,
        email=principal.email,
        roles=principal.roles,
    )


@router.post(
    "/ns/{namespace}/records/{adr_uuid}/decisions",
    response_model=DecisionSummaryOut,
    status_code=201,
    responses=_RESPONSES,
)
def post_decision(
    body: DecisionIn,
    address: RecordAddress = Depends(ref_address),
    caller: SignedInCaller = Depends(_read),
    provider: CatalogStoreProvider = Depends(get_store_provider),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> DecisionSummaryOut:
    """
    Record an accept/reject decision for the record's current digest.

    :param body: Action, optional comment and expected digest.
    :param address: The ADR and the optional ``ref`` query parameter of
        the candidate to decide (omitted for the published row).
    :param caller: The signed-in caller (``read`` required) and their
        access.
    :param provider: Storage provider (overridden by tests).
    :param runtime: Startup configuration state (approval policies).
    :returns: The stored event. It is never redacted: the record and
        its decisions are read with
        :attr:`~app.auth.access.CallerAccess.decide_visibility`, which
        sees only the namespaces the caller reads fully, so its
        ``actor_*``, ``comment`` and ``provenance`` are always set.
    """
    namespace = address.adr.namespace
    request = DecisionRequest(
        address=address,
        action=body.action,
        comment=body.comment,
        expected_digest=body.expected_digest,
    )
    event = record_decision(
        provider,
        request,
        reviewer=reviewer_from(caller.principal),
        policy_config=(
            runtime.config.policy_config_for(namespace) if runtime else None
        ),
        visibility=caller.access.decide_visibility,
    )
    return DecisionSummaryOut.model_validate(
        decision_summary(event, event.digest)
    )
