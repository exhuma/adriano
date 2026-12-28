"""
``GET /api/v1/me``: who the caller is and what they may do per space.

Needs no permission and no sign-in (ADR 0028): a signed-in user without
any permission can still see why they cannot browse, and a signed-out
visitor learns which spaces are public. An anonymous caller
(``signed_in: false``) has no identity and no roles, and decides nowhere.
"""

from fastapi import APIRouter, Depends

from app.auth.deps import Caller, get_caller
from app.config import Settings, get_settings
from app.routers.spaces import may_create_spaces, visible_spaces
from app.schemas.auth import MeOut
from app.spaces.library import library_user

router = APIRouter(prefix="/api/v1", tags=["me"])


@router.get("/me")
def get_me(
    caller: Caller = Depends(get_caller),
    settings: Settings = Depends(get_settings),
) -> MeOut:
    """
    Describe the caller.

    :param caller: The caller, signed in or anonymous, and their access.
    :param settings: Application settings (who may create spaces).
    :returns: Identity, visible spaces, and what the caller may do.
    """
    spaces = visible_spaces(caller)
    principal = caller.principal
    if principal is None:
        return MeOut(
            signed_in=False,
            id=None,
            display=None,
            email=None,
            roles=[],
            is_admin=False,
            may_create_spaces=False,
            spaces=spaces,
        )
    in_person = caller.decider is not None
    return MeOut(
        signed_in=True,
        id=principal.id,
        display=principal.display_name,
        email=principal.email or None,
        roles=sorted(principal.roles),
        is_admin=in_person and principal.is_admin,
        may_create_spaces=in_person
        and may_create_spaces(library_user(principal), settings),
        spaces=spaces,
    )
