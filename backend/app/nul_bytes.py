"""
Refuse NUL characters in the request path and query parameters.

PostgreSQL text cannot hold a NUL character. A NUL in a path segment or
a query parameter that reaches a query makes the database driver raise
``psycopg.DataError``, which no handler maps: the caller got a bare 500
without the cache headers of :mod:`app.http_headers`. No valid
parameter holds a NUL, so :class:`NulBytesMiddleware` refuses, before
any route, every request whose decoded path or decoded query parameter
names or values hold one: 422 with the code :data:`INVALID_PARAMETER`
(ADR 0028).

The query string is decoded as the routes decode it
(:class:`starlette.datastructures.QueryParams`). ``DataError`` is
deliberately not mapped to an answer globally: that would hide real
bugs. The middleware sits inside
:class:`~app.http_headers.CacheHeadersMiddleware`, so its answer
carries the cache headers like every other answer under ``/api/``.
The texts of a request body are checked where they are validated
(:data:`app.domain.nul.WithoutNul`).
"""

from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.domain.nul import NUL

__all__ = ["INVALID_PARAMETER", "NulBytesMiddleware"]

#: The error code of the refusal.
INVALID_PARAMETER = "invalid_parameter"

_DETAIL = "the request path or a query parameter holds a NUL character"


def _holds_nul(scope: Scope) -> bool:
    """
    Tell whether a request's decoded path or query holds a NUL.

    :param scope: ASGI scope of an HTTP request.
    :returns: ``True`` if the path, or the name or value of a query
        parameter, holds a NUL character.
    """
    if NUL in scope["path"]:
        return True
    query = QueryParams(scope["query_string"])
    return any(
        NUL in name or NUL in value for name, value in query.multi_items()
    )


class NulBytesMiddleware:
    """
    Answer 422 to a request with a NUL in its path or query.

    :param app: The wrapped ASGI application.
    """

    def __init__(self, app: ASGIApp) -> None:
        """
        Store the wrapped application.

        :param app: The wrapped ASGI application.
        """
        self.app = app

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        """
        Refuse the request, or pass it through unchanged.

        :param scope: ASGI scope.
        :param receive: ASGI receive channel.
        :param send: ASGI send channel.
        """
        if scope["type"] != "http" or not _holds_nul(scope):
            await self.app(scope, receive, send)
            return
        response = JSONResponse(
            status_code=422,
            content={"detail": _DETAIL, "code": INVALID_PARAMETER},
        )
        await response(scope, receive, send)
