"""
``GET /api/v1/me``: who the caller is and what they may do per namespace.

Needs no permission and no session (ADR 0028): a signed-in user without
any grant can still see why they cannot browse, and a signed-out
visitor learns which namespaces are public. It lists the namespaces the
caller has a grant on and the public ones, in configuration order, each
with the caller's permissions there, whether it is public and whether
the caller may decide in it: each namespace is decided under its own
approval policy, and deciding needs ``read``. An anonymous caller
(``signed_in: false``) has no identity and no roles, and decides
nowhere.
"""

from fastapi import APIRouter, Depends

from app.auth.access import reviewer_eligibility
from app.auth.claims import Principal
from app.auth.deps import Caller, get_caller
from app.catalog_config import CatalogConfig, NamespaceConfig
from app.composition import CatalogRuntime, get_catalog_runtime
from app.schemas.auth import MeNamespaceOut, MeOut, ReviewerOut

router = APIRouter(prefix="/api/v1", tags=["me"])

#: Why an anonymous caller cannot decide anywhere.
_NOT_SIGNED_IN = "not signed in: sign in as a reviewer to decide"


def _reviewer(
    config: CatalogConfig, namespace: str, principal: Principal | None
) -> ReviewerOut:
    """
    Tell whether the caller may decide in a namespace, and why.

    :param config: The loaded configuration.
    :param namespace: Namespace id.
    :param principal: The caller, ``None`` when anonymous.
    :returns: The eligibility; never for an anonymous caller.
    """
    if principal is None:
        return ReviewerOut(eligible=False, reason=_NOT_SIGNED_IN)
    eligibility = reviewer_eligibility(
        config,
        namespace,
        issuer=principal.issuer,
        subject=principal.subject,
        roles=principal.roles,
    )
    return ReviewerOut.model_validate(eligibility)


def _namespace(
    config: CatalogConfig, namespace: NamespaceConfig, caller: Caller
) -> MeNamespaceOut:
    """
    Describe one namespace for the caller.

    :param config: The loaded configuration.
    :param namespace: A namespace the caller has a grant on, or a
        public one.
    :param caller: The caller and their access.
    :returns: Its id, title, whether it is public, the caller's
        permissions and reviewer eligibility.
    """
    return MeNamespaceOut(
        id=namespace.id,
        title=namespace.title,
        public=namespace.grants.public,
        permissions=list(caller.access.permissions_on(namespace.id)),
        reviewer=_reviewer(config, namespace.id, caller.principal),
    )


def _namespaces(
    config: CatalogConfig | None, caller: Caller
) -> list[MeNamespaceOut]:
    """
    Describe the namespaces the caller has a grant on, and public ones.

    :param config: The loaded configuration, if any.
    :param caller: The caller and their access.
    :returns: One entry per namespace, in configuration order.
    """
    if config is None:
        return []
    listed = caller.access.namespaces | caller.access.published
    return [
        _namespace(config, namespace, caller)
        for namespace in config.namespaces
        if namespace.id in listed
    ]


@router.get("/me", response_model=MeOut)
def get_me(
    caller: Caller = Depends(get_caller),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> MeOut:
    """
    Describe the caller.

    :param caller: The caller, signed in or anonymous, and their access.
    :param runtime: Startup state (namespaces, grants and policies).
    :returns: Identity, and per listed namespace the permissions,
        whether it is public and reviewer eligibility.
    """
    config = runtime.config if runtime is not None else None
    namespaces = _namespaces(config, caller)
    principal = caller.principal
    if principal is None:
        return MeOut(
            signed_in=False,
            issuer=None,
            subject=None,
            display=None,
            email=None,
            roles=[],
            namespaces=namespaces,
        )
    return MeOut(
        signed_in=True,
        issuer=principal.issuer,
        subject=principal.subject,
        display=principal.display,
        email=principal.email,
        roles=list(principal.roles),
        namespaces=namespaces,
    )
