"""
FastAPI dependencies: sessions, callers and the guards of the routes.

Users authenticate **only** with the ``__Host-adriano-session`` cookie
(Backend-for-Frontend, ADR 0022); an ``Authorization`` header is
ignored on user routes (CI push tokens are a separate scheme,
:mod:`app.auth.push`). :func:`get_principal` resolves the cookie
through :class:`~app.services.auth_sessions.SessionService` (which
refreshes OIDC tokens inline) and maps the session's verified claims
with :func:`app.auth.claims.principal_from_claims`.
Cookie-authenticated requests with an unsafe method must pass
:func:`app.auth.csrf.check_csrf` (HTTP 403).

A ``GET`` or ``HEAD`` request without a session cookie is anonymous
(ADR 0028): its :class:`Caller` has no principal. Any other request
without a session answers 401, and so does a request with an expired,
unknown or malformed cookie, whatever its method, so the web UI can
sign in again.

Permissions are granted per namespace by the ``access`` blocks loaded
at startup (:mod:`app.config_access`); no configuration means no
permissions. :func:`get_access` collects them into the caller's
:class:`~app.auth.access.CallerAccess`, whose visibility every read of
the catalog passes to the storage port; it shows public namespaces at
the published level to callers who cannot read them, anonymous ones
included. Every route that reads the catalog has one guard:

- :func:`require_visible` on the anonymous read routes: a caller who
  sees no namespace gets 401 when anonymous and 403 when signed in;
- :func:`require_session` on the session-only routes: 401 for an
  anonymous caller, before anything else;
- :func:`require_any` on the session-only routes that need a
  permission: :func:`require_session`, then 403 for a caller who holds
  it on no namespace;
- :func:`require_comparable` on the diff route: :func:`require_visible`,
  then 401 for an anonymous caller and 403 for one who sees the
  addressed namespace only at the published level, before the record
  is looked up.

The other checks per namespace happen where the addressed object is
known.

Public API: :data:`ANONYMOUS_METHODS`, :class:`Caller`,
:class:`SignedInCaller`, :func:`get_oidc_validator`,
:func:`get_idp_client`, :func:`get_session_service`,
:func:`get_login_service`, :func:`get_principal`, :func:`get_access`,
:func:`get_caller`, :func:`require_visible`, :func:`require_session`,
:func:`require_any`, :func:`require_comparable`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Path, Request

from app.auth.access import CallerAccess, caller_access
from app.auth.cipher import SessionCipher
from app.auth.claims import Principal, principal_from_claims
from app.auth.cookies import SESSION_COOKIE, read_cookie
from app.auth.csrf import UNSAFE_METHODS, check_csrf
from app.auth.idp import IdpClient
from app.auth.oidc import OidcValidator, cached_oidc_validator
from app.auth.status import dev_auth_active, ensure_configured
from app.composition import (
    CatalogRuntime,
    get_catalog_runtime,
    get_session_store_provider,
)
from app.config import Settings, get_settings
from app.config_access import Permission
from app.errors import (
    AuthenticationError,
    AuthUnavailableError,
    ForbiddenError,
    NotFoundError,
    mark_anonymous,
)
from app.services.auth_sessions import SessionPolicy, SessionService
from app.services.oidc_login import LoginService
from app.storage.session_port import SessionKind, SessionStoreProvider
from app.tls import ssl_context_from_settings

__all__ = [
    "ANONYMOUS_METHODS",
    "Caller",
    "SignedInCaller",
    "get_access",
    "get_caller",
    "get_idp_client",
    "get_login_service",
    "get_oidc_validator",
    "get_principal",
    "get_session_service",
    "require_any",
    "require_comparable",
    "require_session",
    "require_visible",
]

#: Methods of anonymous requests: without a session cookie, only these
#: read, and only what is public.
ANONYMOUS_METHODS = frozenset({"GET", "HEAD"})


@dataclass(frozen=True, slots=True)
class Caller:
    """
    The caller, signed in or anonymous, with what they may see and do.

    :param principal: Who the caller is; ``None`` for an anonymous
        caller.
    :param access: The namespaces the caller may read and operate, and
        the public ones they see at the published level.
    """

    principal: Principal | None
    access: CallerAccess


@dataclass(frozen=True, slots=True)
class SignedInCaller:
    """
    A caller with a session, as the session-only routes get them.

    :param principal: Who the caller is.
    :param access: What the caller may see and do.
    """

    principal: Principal
    access: CallerAccess


def get_oidc_validator(
    settings: Settings = Depends(get_settings),
) -> OidcValidator | None:
    """
    FastAPI dependency: the OIDC validator, if OIDC is configured.

    Tests override this to inject mocked discovery and keys.

    :param settings: Application settings.
    :returns: The cached validator, or ``None``.
    """
    if not settings.oidc_authority:
        return None
    return cached_oidc_validator(
        settings.oidc_authority,
        settings.oidc_issuer,
        settings.oidc_audience,
        settings.tls_verify,
        settings.extra_ca_certs or (),
    )


def get_idp_client(
    settings: Settings = Depends(get_settings),
    oidc: OidcValidator | None = Depends(get_oidc_validator),
) -> IdpClient | None:
    """
    FastAPI dependency: the confidential OIDC client, if configured.

    Tests override this to inject a mocked token endpoint.

    :param settings: Application settings.
    :param oidc: The validator of the same provider.
    :returns: The client, or ``None`` without OIDC.
    """
    if (
        oidc is None
        or settings.oidc_client_id is None
        or settings.oidc_client_secret is None
    ):
        return None
    return IdpClient(
        oidc,
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_client_secret,
        scope=settings.oidc_scope,
        ssl_context=ssl_context_from_settings(settings),
    )


def _accepted_kinds(
    settings: Settings, idp: IdpClient | None
) -> set[SessionKind]:
    """
    List the session kinds the current configuration accepts.

    :param settings: Application settings.
    :param idp: The OIDC client, if configured.
    :returns: The kinds.
    """
    kinds: set[SessionKind] = set()
    if idp is not None:
        kinds.add(SessionKind.OIDC)
    if dev_auth_active(settings):
        kinds.add(SessionKind.DEV)
    return kinds


def get_session_service(
    settings: Settings = Depends(get_settings),
    provider: SessionStoreProvider = Depends(get_session_store_provider),
    idp: IdpClient | None = Depends(get_idp_client),
) -> SessionService | None:
    """
    FastAPI dependency: the session service, if sessions are configured.

    :param settings: Application settings.
    :param provider: Session storage.
    :param idp: The OIDC client, if configured.
    :returns: The service, or ``None`` without ``ADRIANO_SESSION_KEY``.
    """
    if settings.session_key is None:
        return None
    return SessionService(
        provider,
        SessionCipher(settings.session_key),
        SessionPolicy.from_settings(settings),
        accepted=_accepted_kinds(settings, idp),
        idp=idp,
    )


def get_login_service(
    settings: Settings = Depends(get_settings),
    provider: SessionStoreProvider = Depends(get_session_store_provider),
    idp: IdpClient | None = Depends(get_idp_client),
    sessions: SessionService | None = Depends(get_session_service),
) -> LoginService:
    """
    FastAPI dependency: the OIDC sign-in flow.

    :param settings: Application settings.
    :param provider: Session storage.
    :param idp: The OIDC client.
    :param sessions: The session service.
    :returns: The service.
    :raises NotFoundError: If OIDC is not configured (HTTP 404).
    """
    if idp is None or sessions is None or settings.session_key is None:
        raise NotFoundError(
            "OIDC sign-in is not configured", code="oidc_not_configured"
        )
    return LoginService(
        provider, SessionCipher(settings.session_key), idp, sessions
    )


def _not_authenticated(
    detail: str = "authentication required: sign in first",
) -> AuthenticationError:
    """
    Build the 401 of a request that needs a session and has none.

    :param detail: What the caller is told; by default to sign in.
    :returns: The error (code ``not_authenticated``).
    """
    return AuthenticationError(
        detail, code="not_authenticated", token_presented=False
    )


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


def _is_anonymous(request: Request) -> bool:
    """
    Tell whether a request is anonymous.

    :param request: The request.
    :returns: ``True`` for a ``GET`` or ``HEAD`` that sends no session
        cookie at all; a malformed one still counts as sent.
    """
    return (
        request.method in ANONYMOUS_METHODS
        and SESSION_COOKIE not in request.cookies
    )


def get_principal(
    request: Request,
    settings: Settings = Depends(get_settings),
    sessions: SessionService | None = Depends(get_session_service),
) -> Principal | None:
    """
    FastAPI dependency: authenticate the session cookie.

    Synchronous on purpose: FastAPI runs it in a worker thread, so the
    database lookup and a (rare) token refresh or discovery/JWKS fetch
    never block the event loop.

    :param request: The request (cookie, method, CSRF headers).
    :param settings: Application settings.
    :param sessions: The session service.
    :returns: The principal; ``None`` for an anonymous request (see
        :data:`ANONYMOUS_METHODS`), which is marked so that its hidden
        objects' 404s tell the caller to sign in
        (:func:`app.errors.mark_anonymous`).
    :raises AuthUnavailableError: If authentication is not configured
        or the IdP is unreachable (HTTP 503).
    :raises AuthenticationError: If a request that is not anonymous
        has no usable session (HTTP 401).
    :raises ForbiddenError: If an unsafe request fails the CSRF check
        (HTTP 403, code ``csrf_failed``).
    """
    ensure_configured(settings)
    cookie = read_cookie(request, SESSION_COOKIE)
    if cookie is None:
        if _is_anonymous(request):
            mark_anonymous(request)
            return None
        raise _not_authenticated()
    if request.method in UNSAFE_METHODS:
        check_csrf(request)
    if sessions is None:
        raise AuthUnavailableError(
            "sessions are not configured; set ADRIANO_SESSION_KEY",
            code="auth_unconfigured",
        )
    active = sessions.authenticate(cookie)
    return principal_from_claims(
        active.claims, roles_claim=settings.oidc_roles_claim
    )


def get_access(
    principal: Principal | None = Depends(get_principal),
    runtime: CatalogRuntime | None = Depends(get_catalog_runtime),
) -> CallerAccess:
    """
    FastAPI dependency: what the caller may read and operate.

    :param principal: The authenticated caller, ``None`` when
        anonymous.
    :param runtime: Startup state (the loaded configuration).
    :returns: The caller's access (nothing without configuration).
    """
    config = runtime.config if runtime is not None else None
    if principal is None:
        return caller_access(config, (), signed_in=False)
    return caller_access(config, principal.roles, signed_in=True)


def get_caller(
    principal: Principal | None = Depends(get_principal),
    access: CallerAccess = Depends(get_access),
) -> Caller:
    """
    FastAPI dependency: the caller, signed in or anonymous, and access.

    Requires nothing; :func:`require_visible`, :func:`require_session`
    and :func:`require_any` refuse callers.

    :param principal: The authenticated caller, ``None`` when
        anonymous.
    :param access: What the caller may read and operate.
    :returns: The caller.
    """
    return Caller(principal, access)


def require_visible(caller: Caller = Depends(get_caller)) -> Caller:
    """
    FastAPI dependency: refuse a caller who can see no namespace.

    Guards the anonymous read routes. A caller who sees only public
    namespaces passes.

    :param caller: The caller and their access.
    :returns: The caller.
    :raises AuthenticationError: If an anonymous caller sees nothing
        (HTTP 401 ``not_authenticated``).
    :raises ForbiddenError: If a signed-in caller sees nothing (HTTP
        403 ``permission_required``).
    """
    if caller.access.visibility.namespaces:
        return caller
    if caller.principal is None:
        raise _not_authenticated()
    raise _permission_required(Permission.READ)


def require_session(caller: Caller = Depends(get_caller)) -> SignedInCaller:
    """
    FastAPI dependency: refuse anonymous callers.

    Guards the session-only routes, before anything else they check.

    :param caller: The caller and their access.
    :returns: The signed-in caller.
    :raises AuthenticationError: If the caller is anonymous (HTTP 401
        ``not_authenticated``).
    """
    if caller.principal is None:
        raise _not_authenticated()
    return SignedInCaller(caller.principal, caller.access)


def require_any(*permissions: Permission) -> Callable[..., SignedInCaller]:
    """
    Build a dependency that requires a session and a permission.

    Session-only: an anonymous caller gets 401 first
    (:func:`require_session`). The caller then passes with any of the
    permissions on at least one namespace. Use as
    ``Depends(require_any(Permission.READ))``; what the caller may do
    in a given namespace is checked where that namespace is known.

    :param permissions: The accepted permissions.
    :returns: A dependency returning the signed-in caller.
    """

    def _check(
        caller: SignedInCaller = Depends(require_session),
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
    (:meth:`~app.auth.access.CallerAccess.can_compare`, ADR 0028). It
    runs before the record is looked up, so the answer is the same for
    every UUID of the namespace. A namespace the caller cannot see at
    all passes, and its lookup answers 404 like an unknown one.

    :param namespace: The ``{namespace}`` path parameter, which the
        route's address documents.
    :param caller: The caller and their access.
    :returns: The caller.
    :raises AuthenticationError: If the caller is anonymous (HTTP 401
        ``not_authenticated``, telling them to sign in to compare).
    :raises ForbiddenError: If the caller sees the namespace only at
        the published level (HTTP 403 ``permission_required``).
    """
    access = caller.access
    if access.can_compare(namespace):
        return caller
    if caller.principal is None:
        raise _not_authenticated("sign in to compare revisions")
    if namespace in access.visibility.namespaces:
        raise _permission_required(
            Permission.READ,
            detail="the 'read' permission on this namespace is required "
            "to compare revisions; ask an administrator for a role that "
            "grants it",
        )
    return caller
