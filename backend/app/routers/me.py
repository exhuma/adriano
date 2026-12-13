"""
``GET /api/v1/me``: caller identity and what they may do per namespace.

Needs authentication only (no permission), so a signed-in user without
any grant can still see why they cannot browse. It lists only the
namespaces the caller has a grant on, each with the caller's
permissions there and whether they may decide in it: each namespace is
decided under its own approval policy, and deciding needs ``read``.
"""

from fastapi import APIRouter, Depends

from app.auth.access import reviewer_eligibility
from app.auth.deps import Caller, get_caller
from app.catalog_config import CatalogConfig, NamespaceConfig
from app.composition import CatalogRuntime, get_catalog_runtime
from app.schemas.auth import MeNamespaceOut, MeOut, ReviewerOut

router = APIRouter(prefix="/api/v1", tags=["me"])


def _namespace(
    config: CatalogConfig, namespace: NamespaceConfig, caller: Caller
) -> MeNamespaceOut:
    """
    Describe one namespace for the caller.

    :param config: The loaded configuration.
    :param namespace: A namespace the caller has a grant on.
    :param caller: The authenticated caller and their access.
    :returns: Its id, title, the caller's permissions and reviewer
        eligibility.
    """
    principal = caller.principal
    reviewer = reviewer_eligibility(
        config,
        namespace.id,
        issuer=principal.issuer,
        subject=principal.subject,
        roles=principal.roles,
    )
    return MeNamespaceOut(
        id=namespace.id,
        title=namespace.title,
        permissions=list(caller.access.permissions_on(namespace.id)),
        reviewer=ReviewerOut.model_validate(reviewer),
    )


@router.get("/me", response_model=MeOut)
def get_me(
    caller: Caller = Depends(get_caller),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> MeOut:
    """
    Describe the caller.

    :param caller: The authenticated caller and their access.
    :param runtime: Startup state (namespaces, grants and policies).
    :returns: Identity, and per granted namespace the permissions and
        reviewer eligibility.
    """
    config = runtime.config if runtime is not None else None
    namespaces = config.namespaces if config is not None else ()
    principal = caller.principal
    return MeOut(
        issuer=principal.issuer,
        subject=principal.subject,
        display=principal.display,
        email=principal.email,
        roles=list(principal.roles),
        namespaces=[
            _namespace(config, ns, caller)
            for ns in namespaces
            if config is not None and ns.id in caller.access.namespaces
        ],
    )
