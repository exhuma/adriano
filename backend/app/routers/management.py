"""
What the routes that manage spaces, sources and runners share.

They are thin: the ``purveyor`` library checks who may do what, and
answers 404 for a space the caller has no permission in, 403 for one they
don't manage, 409 for a change that contradicts the stored state and 422
for a value that breaks a rule. Every change needs a person in a browser,
never an agent.
"""

from typing import Annotated

from fastapi import Depends, Path, Request
from purveyor.identity import Principal as LibraryUser

from app.auth.deps import SignedInCaller as SignedIn
from app.auth.deps import get_sign_in, require_session
from app.composition import get_library
from app.routers.request_params import error_responses
from app.spaces.library import Library, library_user

__all__ = ["RESPONSES", "Person", "Reader", "Services", "SpaceSlug"]

RESPONSES = error_responses(401, 403, 404, 409, 422)


def _person(request: Request) -> LibraryUser:
    """
    FastAPI dependency: the person who sends the request.

    :param request: The request.
    :returns: The person.
    :raises turnstile.errors.TurnstileError: For anybody but a person in
        a browser (HTTP 401 or 403).
    """
    return library_user(get_sign_in(request).person(request).user)


def _reader(caller: SignedIn = Depends(require_session)) -> LibraryUser:
    """
    FastAPI dependency: who is signed in, themselves or by an agent.

    :param caller: The caller.
    :returns: The person, or the owner of the agent.
    """
    return library_user(caller.principal)


type Person = Annotated[LibraryUser, Depends(_person)]
type Reader = Annotated[LibraryUser, Depends(_reader)]
type Services = Annotated[Library, Depends(get_library, scope="function")]
type SpaceSlug = Annotated[str, Path(description="Short name of the space.")]
