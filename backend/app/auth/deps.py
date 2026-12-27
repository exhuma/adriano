"""
FastAPI dependencies: who calls, and the guards of the routes.

:mod:`turnstile` tells who sends a request (:mod:`app.auth.sign_in`): a
person with the session cookie of a browser, or an agent with a bearer
token that acts for its owner. A request with neither is anonymous (ADR
0028): its :class:`Caller` has no principal. An invalid cookie or token
answers 401, whatever the method, so the web UI can sign in again. CI
push tokens are a separate scheme (:mod:`app.auth.push`).

Permissions are granted per namespace by the ``access`` blocks loaded
at startup (:mod:`app.config_access`); no configuration means no
permissions. :func:`get_access` collects them into the caller's
:class:`~app.auth.access.CallerAccess`, whose visibility every read of
the catalog passes to the storage port; it shows public namespaces at
the published level to callers who cannot read them, anonymous ones
included. Every route that reads the catalog has one guard:

- :func:`require_visible` on the anonymous read routes: a caller who
  sees no namespace gets 401 when anonymous and 403 when signed in;
- :func:`require_session` on the read routes for signed-in callers: 401
  for an anonymous caller, before anything else;
- :func:`require_person` on every route that decides or changes
  something: also 403 for an agent, and for a request that another
  website may have sent;
- :func:`require_any` on the routes that need a permission:
  :func:`require_session` or :func:`require_person` first, then 403 for
  a caller who holds it on no namespace;
- :func:`require_comparable` on the diff route: :func:`require_visible`,
  then 401 for an anonymous caller and 403 for one who sees the
  addressed namespace only at the published level, before the record
  is looked up.

The other checks per namespace happen where the addressed object is
known.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Path, Request
from turnstile.errors import UnauthorizedError
from turnstile.identity import Caller as Identity
from turnstile.identity import Principal
from turnstile.web import SignIn

from app.auth.access import CallerAccess, caller_access
from app.composition import CatalogRuntime, get_catalog_runtime
from app.config_access import Permission
from app.errors import ForbiddenError, mark_anonymous

__all__ = [
    "Caller",
    "SignedInCaller",
    "get_access",
    "get_caller",
    "get_identity",
    "get_sign_in",
    "require_any",
    "require_comparable",
    "require_person",
    "require_session",
    "require_visible",
]


@dataclass(frozen=True, slots=True)
class Caller:
    """
    The caller, signed in or anonymous, with what they may see and do.

    :param principal: Who the caller is; ``None`` for an anonymous
        caller.
    :param access: The namespaces the caller may read and operate, and
        the public ones they see at the published level.
    :param decider: The caller if they may decide at all: a person,
        never an agent.
    """

    principal: Principal | None
    access: CallerAccess
    decider: Principal | None


@dataclass(frozen=True, slots=True)
class SignedInCaller:
    """
    A signed-in caller, as the routes that need one get them.

    :param principal: Who the caller is.
    :param access: What the caller may see and do.
    """

    principal: Principal
    access: CallerAccess


def _permission_required(
    *permissions: Permission, detail: str | None = None
) -> ForbiddenError:
    """
    Build the 403 of a caller who lacks one of *permissions*.

    :param permissions: The accepted permissions.
    :param detail: What the caller is told; by default that they hold
        none of *permissions* anywhere.
    :returns: The error (code ``permission_required``).
    """
    wanted = " or ".join(f"'{permission}'" for permission in permissions)
    return ForbiddenError(
        detail
        or f"the {wanted} permission is required; ask an administrator "
        "for a role that grants it",
        code="permission_required",
    )


def get_sign_in(request: Request) -> SignIn:
    """
    FastAPI dependency: the sign-in built at startup.

    :param request: The request.
    :returns: The sign-in of the application.
    """
    return request.app.state.sign_in


def get_identity(
    request: Request, sign_in: SignIn = Depends(get_sign_in)
) -> Identity | None:
    """
    FastAPI dependency: who sends the request.

    Synchronous on purpose: FastAPI runs it in a worker thread, so the
    database lookup and a (rare) token refresh never block the event
    loop.

    :param request: The request.
    :param sign_in: The sign-in.
    :returns: The person or agent; ``None`` for an anonymous request,
        which is marked so that its hidden objects' 404s tell the
        caller to sign in (:func:`app.errors.mark_anonymous`).
    :raises turnstile.errors.UnauthorizedError: If the cookie or token
        is not valid (HTTP 401).
    """
    identity = sign_in.identify(request)
    if identity is None:
        mark_anonymous(request)
    return identity


def _access(
    runtime: CatalogRuntime | None, principal: Principal | None
) -> CallerAccess:
    """
    Collect what the caller may read and operate.

    :param runtime: Startup state (the loaded configuration).
    :param principal: The caller, ``None`` when anonymous.
    :returns: The caller's access (nothing without configuration).
    """
    config = runtime.config if runtime is not None else None
    if principal is None:
        return caller_access(config, (), signed_in=False)
    return caller_access(config, principal.roles, signed_in=True)


def get_caller(
    identity: Identity | None = Depends(get_identity),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> Caller:
    """
    FastAPI dependency: the caller, signed in or anonymous, and access.

    Requires nothing; the ``require_*`` dependencies refuse callers.

    :param identity: Who sends the request, ``None`` when anonymous.
    :param runtime: Startup state (the loaded configuration).
    :returns: The caller.
    """
    principal = identity.user if identity is not None else None
    in_person = identity is not None and identity.in_person
    return Caller(
        principal,
        _access(runtime, principal),
        decider=principal if in_person else None,
    )


def get_access(caller: Caller = Depends(get_caller)) -> CallerAccess:
    """
    FastAPI dependency: what the caller may read and operate.

    :param caller: The caller, signed in or anonymous.
    :returns: Their access.
    """
    return caller.access


def require_visible(caller: Caller = Depends(get_caller)) -> Caller:
    """
    FastAPI dependency: refuse a caller who can see no namespace.

    Guards the anonymous read routes. A caller who sees only public
    namespaces passes.

    :param caller: The caller and their access.
    :returns: The caller.
    :raises turnstile.errors.UnauthorizedError: If an anonymous caller
        sees nothing (HTTP 401).
    :raises ForbiddenError: If a signed-in caller sees nothing (HTTP
        403 ``permission_required``).
    """
    if caller.access.visibility.namespaces:
        return caller
    if caller.principal is None:
        raise UnauthorizedError("sign in first")
    raise _permission_required(Permission.READ)


def require_session(caller: Caller = Depends(get_caller)) -> SignedInCaller:
    """
    FastAPI dependency: refuse anonymous callers.

    Guards the read routes that show nothing to visitors, before
    anything else they check. An agent passes: it reads what its owner
    may read.

    :param caller: The caller and their access.
    :returns: The signed-in caller.
    :raises turnstile.errors.UnauthorizedError: If the caller is
        anonymous (HTTP 401).
    """
    if caller.principal is None:
        raise UnauthorizedError("sign in first")
    return SignedInCaller(caller.principal, caller.access)


def require_person(
    request: Request,
    sign_in: SignIn = Depends(get_sign_in),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> SignedInCaller:
    """
    FastAPI dependency: refuse everyone but people in a browser.

    Guards every route that decides or changes something, before
    anything else it checks.

    :param request: The request.
    :param sign_in: The sign-in.
    :param runtime: Startup state (the loaded configuration).
    :returns: The signed-in person.
    :raises turnstile.errors.UnauthorizedError: If nobody is signed in
        (HTTP 401).
    :raises turnstile.errors.ForbiddenError: If the caller is an agent,
        or the request may come from another website (HTTP 403).
    """
    principal = sign_in.person(request).user
    return SignedInCaller(principal, _access(runtime, principal))


def require_any(
    permissions: Collection[Permission],
    guard: Callable[..., SignedInCaller] = require_session,
) -> Callable[..., SignedInCaller]:
    """
    Build a dependency that requires a signed-in caller and a permission.

    The caller passes with any of the permissions on at least one
    namespace. Use as ``Depends(require_any([Permission.READ]))``; what
    the caller may do in a given namespace is checked where that
    namespace is known.

    :param permissions: The accepted permissions.
    :param guard: Who may call at all, checked first:
        :func:`require_session` or :func:`require_person`.
    :returns: A dependency returning the signed-in caller.
    """

    def _check(
        caller: SignedInCaller = Depends(guard),
    ) -> SignedInCaller:
        """
        Refuse callers who hold none of the permissions anywhere.

        :param caller: The signed-in caller and their access.
        :returns: The caller.
        :raises ForbiddenError: If no namespace grants a permission.
        """
        if not any(caller.access.holds_anywhere(p) for p in permissions):
            raise _permission_required(*permissions)
        return caller

    return _check


def require_comparable(
    namespace: Annotated[str, Path(include_in_schema=False)],
    caller: Caller = Depends(require_visible),
) -> Caller:
    """
    FastAPI dependency: refuse a diff to a caller who cannot compare.

    Comparing revisions needs ``read`` on the addressed namespace
    (:meth:`~app.auth.access.CallerAccess.can_read`, ADR 0028). It
    runs before the record is looked up, so the answer is the same for
    every UUID of the namespace. A namespace the caller cannot see at
    all passes, and its lookup answers 404 like an unknown one.

    :param namespace: The ``{namespace}`` path parameter, which the
        route's address documents.
    :param caller: The caller and their access.
    :returns: The caller.
    :raises turnstile.errors.UnauthorizedError: If the caller is
        anonymous (HTTP 401, telling them to sign in to compare).
    :raises ForbiddenError: If the caller sees the namespace only at
        the published level (HTTP 403 ``permission_required``).
    """
    access = caller.access
    if access.can_read(namespace):
        return caller
    if caller.principal is None:
        raise UnauthorizedError("sign in to compare revisions")
    if access.visibility.can_read(namespace):
        raise _permission_required(
            Permission.READ,
            detail="the 'read' permission on this namespace is required "
            "to compare revisions; ask an administrator for a role that "
            "grants it",
        )
    return caller
