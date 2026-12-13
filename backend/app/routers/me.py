"""
``GET /api/v1/me``: caller identity, permissions, reviewer eligibility.

Needs authentication only (no permission), so a signed-in user without
any role can still see why they cannot browse. Reviewer eligibility is
reported per configured namespace, because each namespace is decided
under its own approval policy.
"""

from fastapi import APIRouter, Depends

from app.auth.deps import Principal, get_permissions, get_principal
from app.auth.rbac import Permission, reviewer_eligibility
from app.catalog_config import NamespaceConfig
from app.composition import CatalogRuntime, get_catalog_runtime
from app.schemas.auth import MeNamespaceOut, MeOut, ReviewerOut

router = APIRouter(prefix="/api/v1", tags=["me"])


def _namespace(
    namespace: NamespaceConfig, principal: Principal
) -> MeNamespaceOut:
    """
    Describe one namespace for the caller.

    :param namespace: The configured namespace.
    :param principal: The authenticated caller.
    :returns: Its id, title and the caller's reviewer eligibility.
    """
    reviewer = reviewer_eligibility(
        namespace.policy,
        issuer=principal.issuer,
        subject=principal.subject,
        roles=principal.roles,
    )
    return MeNamespaceOut(
        id=namespace.id,
        title=namespace.title,
        reviewer=ReviewerOut.model_validate(reviewer),
    )


@router.get("/me", response_model=MeOut)
def get_me(
    principal: Principal = Depends(get_principal),
    permissions: frozenset[Permission] = Depends(get_permissions),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> MeOut:
    """
    Describe the caller.

    :param principal: The authenticated caller.
    :param permissions: The caller's permissions.
    :param runtime: Startup state (namespaces and their policies).
    :returns: Identity, permissions and reviewer eligibility per
        namespace.
    """
    namespaces = runtime.config.namespaces if runtime is not None else ()
    return MeOut(
        issuer=principal.issuer,
        subject=principal.subject,
        display=principal.display,
        email=principal.email,
        roles=list(principal.roles),
        permissions=sorted(permissions),
        namespaces=[_namespace(ns, principal) for ns in namespaces],
    )
