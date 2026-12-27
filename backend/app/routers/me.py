"""
``GET /api/v1/me``: who the caller is and what they may do per space.

Needs no permission and no sign-in (ADR 0028): a signed-in user without
any grant can still see why they cannot browse, and a signed-out
visitor learns which spaces are public. It lists the spaces the
caller has a grant on and the public ones, in configuration order, each
with the caller's permissions there, whether it is public and whether
the caller may decide in it: each space is decided under its own
approval policy, and deciding needs ``read``. An anonymous caller
(``signed_in: false``) has no identity and no roles, and decides
nowhere.
"""

from fastapi import APIRouter, Depends

from app.auth.access import reviewer_eligibility
from app.auth.deps import Caller, get_caller
from app.catalog_config import CatalogConfig, SpaceConfig
from app.composition import CatalogRuntime, get_catalog_runtime
from app.schemas.auth import MeOut, MeSpaceOut, ReviewerOut

router = APIRouter(prefix="/api/v1", tags=["me"])


def _space(
    config: CatalogConfig, space: SpaceConfig, caller: Caller
) -> MeSpaceOut:
    """
    Describe one space for the caller.

    :param config: The loaded configuration.
    :param space: A space the caller has a grant on, or a
        public one.
    :param caller: The caller and their access.
    :returns: Its id, title, whether it is public, the caller's
        permissions and reviewer eligibility.
    """
    return MeSpaceOut(
        id=space.id,
        title=space.title,
        public=space.grants.public,
        permissions=list(caller.access.permissions_on(space.id)),
        reviewer=ReviewerOut.model_validate(
            reviewer_eligibility(
                config, space.id, caller.decider, caller.access
            )
        ),
    )


def _spaces(config: CatalogConfig | None, caller: Caller) -> list[MeSpaceOut]:
    """
    Describe the spaces the caller has a grant on, and public ones.

    :param config: The loaded configuration, if any.
    :param caller: The caller and their access.
    :returns: One entry per space, in configuration order.
    """
    if config is None:
        return []
    listed = caller.access.spaces | caller.access.published
    return [
        _space(config, space, caller)
        for space in config.spaces
        if space.id in listed
    ]


@router.get("/me", response_model=MeOut)
def get_me(
    caller: Caller = Depends(get_caller),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> MeOut:
    """
    Describe the caller.

    :param caller: The caller, signed in or anonymous, and their access.
    :param runtime: Startup state (spaces, grants and policies).
    :returns: Identity, and per listed space the permissions,
        whether it is public and reviewer eligibility.
    """
    config = runtime.config if runtime is not None else None
    spaces = _spaces(config, caller)
    principal = caller.principal
    if principal is None:
        return MeOut(
            signed_in=False,
            id=None,
            display=None,
            email=None,
            roles=[],
            spaces=spaces,
        )
    return MeOut(
        signed_in=True,
        id=principal.id,
        display=principal.display_name,
        email=principal.email or None,
        roles=sorted(principal.roles),
        spaces=spaces,
    )
