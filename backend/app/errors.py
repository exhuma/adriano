"""Domain exception classes and their FastAPI handler registration.

Domain errors are plain Python exceptions raised by the service
layer. Routers never translate built-in exceptions (``ValueError``,
``KeyError``) into HTTP responses; instead every error condition that
can cross a layer boundary gets its own exception class here, mapped
to an explicit HTTP status code by a registered handler.


Error bodies are ``{"detail": "<message>"}``; errors constructed with
a machine-readable ``code`` add ``"code": "<code>"`` next to it (the
authentication and authorization errors always do). The errors of the
sign-in library (:mod:`turnstile`) get the same body, on its own routes
below ``/auth`` as well. An optional
``hint`` (what the caller or an operator can do about it) adds
``"hint": "<hint>"``, and ``extra`` adds further JSON members (for
example the ``issues`` list of a refused candidate document).

**Hidden looks like missing.** An object the caller may not see is
answered like an unknown one: :class:`UnknownOrHiddenError`, the same
404 body for both. For an anonymous caller (ADR 0028) the handler adds
``"hint": "sign in to see more"`` to that body, the same for hidden and
unknown objects, so no service needs to know who asks. The
authentication dependency marks such a request with
:func:`mark_anonymous`; signed-in callers get the body unchanged.
"""

import json
from collections.abc import Awaitable, Callable, Mapping
from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from turnstile.errors import TurnstileError
from turnstile.web import add_error_handler

from app.domain.frontmatter import JsonValue


class AdrianoError(Exception):
    """Base class for all domain exceptions raised by the services.

    :param message: Human-readable description of the error.
    :param code: Optional machine-readable error code.
    :param hint: Optional recovery advice for the caller or operator.
    :param extra: Optional further JSON members of the error body.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        hint: str | None = None,
        extra: Mapping[str, JsonValue] | None = None,
    ) -> None:
        """
        Store the message, code, hint and extra members.

        :param message: Human-readable description of the error.
        :param code: Optional machine-readable error code.
        :param hint: Optional recovery advice.
        :param extra: Optional further JSON members of the error body.
        """
        super().__init__(message)
        self.message = message
        self.code = code
        self.hint = hint
        self.extra: Mapping[str, JsonValue] = dict(extra or {})

    def body(self) -> dict[str, JsonValue]:
        """
        Build the JSON error body.

        :returns: ``detail`` plus ``code``/``hint`` when set, plus
            :attr:`extra`.
        """
        content: dict[str, JsonValue] = {"detail": self.message}
        if self.code is not None:
            content["code"] = self.code
        if self.hint is not None:
            content["hint"] = self.hint
        for key, value in self.extra.items():
            content.setdefault(key, value)
        return content

    @property
    def headers(self) -> Mapping[str, str]:
        """
        Extra response headers for this error.

        :returns: Header names and values (none by default).
        """
        return {}


class ConfigurationError(AdrianoError):
    """Raised when ``catalog.yaml`` or a related setting is invalid."""


class NotFoundError(AdrianoError):
    """Raised when a requested catalog resource does not exist."""


class UnknownOrHiddenError(NotFoundError):
    """
    Raised for an object that is unknown or that the caller may not see.

    Both cases must answer the same 404, so the caller cannot tell them
    apart. An anonymous caller also gets :data:`SIGN_IN_HINT` (module
    docstring).
    """


class ConflictError(AdrianoError):
    """Raised when a write conflicts with existing state (HTTP 409)."""


class DecisionExistsError(ConflictError):
    """Raised when the ADR already has a decision for the digest."""


class CandidateExistsError(ConflictError):
    """Raised when a create-only candidate write finds an existing row."""


class DeliveryExistsError(ConflictError):
    """Raised when an intake run with the same delivery id exists."""


class ForbiddenError(AdrianoError):
    """Raised when the caller lacks permission for an action."""


class ValidationFailedError(AdrianoError):
    """Raised when submitted content fails validation (HTTP 422)."""


class PayloadTooLargeError(AdrianoError):
    """Raised when a request body or document exceeds a limit (HTTP 413)."""


class AuthenticationError(AdrianoError):
    """
    Raised when a request has no acceptable credentials (HTTP 401).

    Used for the push tokens of candidate intake; who calls the user
    routes is up to :mod:`turnstile`, with its own errors. The response
    carries ``WWW-Authenticate:
    Bearer`` (RFC 6750), with ``error="invalid_token"`` when credentials
    were presented.

    :param message: Human-readable reason (never contains a secret).
    :param code: Machine-readable error code.
    :param token_presented: Whether the request carried credentials.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str,
        token_presented: bool = True,
        hint: str | None = None,
    ) -> None:
        """
        Store the reason.

        :param message: Human-readable reason.
        :param code: Machine-readable error code.
        :param token_presented: Whether the request carried a token.
        :param hint: Optional recovery advice.
        """
        super().__init__(message, code=code, hint=hint)
        self.token_presented = token_presented

    @property
    def headers(self) -> Mapping[str, str]:
        """
        Build the ``WWW-Authenticate`` challenge.

        :returns: The challenge header.
        """
        if self.token_presented:
            return {"WWW-Authenticate": 'Bearer error="invalid_token"'}
        return {"WWW-Authenticate": "Bearer"}


class RegistrationsNotSyncedError(AdrianoError):
    """
    Raised when pushes cannot run safely (HTTP 503).

    The source registrations are not synced with the database, so the
    configuration may disagree with the stored registrations (see
    :class:`app.composition.CatalogState`).
    """


class ConfigUnavailableError(AdrianoError):
    """
    Raised when the catalog file was not loaded (HTTP 503).

    Without it no namespace or registration is known, so a request
    that acts on them cannot be checked. The file is read at startup
    only: fixing it needs a restart.
    """


class LeaseLostError(AdrianoError):
    """
    Raised when an ingest runner no longer holds its namespace's lease.

    Its lease connection dropped, so the lock may already belong to
    another runner. Never answered over HTTP: ``adriano runner`` exits
    with code 1 and the orchestrator restarts it.
    """


_STATUS_BY_ERROR: dict[type[AdrianoError], int] = {
    ConfigurationError: 500,
    AuthenticationError: 401,
    RegistrationsNotSyncedError: 503,
    ConfigUnavailableError: 503,
    NotFoundError: 404,
    ConflictError: 409,
    ForbiddenError: 403,
    ValidationFailedError: 422,
    PayloadTooLargeError: 413,
}


#: The hint an anonymous caller gets on :class:`UnknownOrHiddenError`.
SIGN_IN_HINT = "sign in to see more"

#: The hint of an error caused by a catalog file that did not load at
#: startup: the file is read only then.
CONFIG_FILE_HINT = (
    "fix the catalog file (adriano check-config) and restart Adriano"
)

#: The request state attribute :func:`mark_anonymous` sets.
_ANONYMOUS_STATE = "anonymous_caller"


def mark_anonymous(request: Request) -> None:
    """
    Record that a request's caller is anonymous.

    Called where the caller is authenticated
    (:func:`app.auth.deps.get_identity`), so the error handlers can add
    :data:`SIGN_IN_HINT` without asking anyone else.

    :param request: The request of an anonymous caller.
    """
    setattr(request.state, _ANONYMOUS_STATE, True)


def _is_anonymous(request: Request) -> bool:
    """
    Tell whether :func:`mark_anonymous` marked a request.

    :param request: The request.
    :returns: ``True`` for an anonymous caller.
    """
    return getattr(request.state, _ANONYMOUS_STATE, False) is True


def _error_body(exc: AdrianoError, request: Request) -> dict[str, JsonValue]:
    """
    Build the JSON body of an error for the caller of a request.

    :param exc: The error.
    :param request: The request that raised it.
    :returns: :meth:`AdrianoError.body`, with :data:`SIGN_IN_HINT` as
        the hint of an :class:`UnknownOrHiddenError` for an anonymous
        caller.
    """
    content = exc.body()
    if isinstance(exc, UnknownOrHiddenError) and _is_anonymous(request):
        content["hint"] = SIGN_IN_HINT
    return content


def register_handlers(app: FastAPI) -> None:
    """Register exception handlers for every domain error class.

    :param app: The FastAPI application under construction.
    """
    for error_type, status_code in _STATUS_BY_ERROR.items():
        app.add_exception_handler(error_type, _make_handler(status_code))
    _register_sign_in_errors(app)


def _register_sign_in_errors(app: FastAPI) -> None:
    """
    Answer the errors of the sign-in library in Adriano's own form.

    The library chooses status, code and headers; only its ``message``
    is renamed to ``detail``.

    :param app: The FastAPI application under construction.
    """
    add_error_handler(app)
    answer = app.exception_handlers[TurnstileError]

    def _handler(request: Request, exc: Exception) -> JSONResponse:
        """
        Rewrite the library's answer.

        :param request: The incoming request.
        :param exc: The raised error.
        :returns: The response with ``detail`` and ``code``.
        """
        response = answer(request, exc)
        body = json.loads(response.body)
        challenge = response.headers.get("www-authenticate")
        return JSONResponse(
            {"detail": body["message"], "code": body["code"]},
            response.status_code,
            {"WWW-Authenticate": challenge} if challenge else None,
        )

    app.add_exception_handler(TurnstileError, _handler)


def _make_handler(
    status_code: int,
) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    """Build a handler closure for one domain-error status code.

    :param status_code: HTTP status code to return for this error
        class.
    :returns: An async FastAPI exception handler.
    """

    async def _handler(request: Request, exc: Exception) -> JSONResponse:
        """Map a domain exception to a JSON error response.

        :param request: The incoming request (who the caller is).
        :param exc: The raised domain exception.
        :returns: A JSON response carrying the error detail.
        """
        error = cast(AdrianoError, exc)
        return JSONResponse(
            status_code=status_code,
            content=_error_body(error, request),
            headers=dict(error.headers),
        )

    return _handler
