"""
Cache headers of the API and sign-in responses.

What ``/api/`` and ``/auth/`` answer depends on the session cookie:
one URL shows a signed-out visitor the public namespaces and a
signed-in user what they may read (ADR 0028).
:class:`CacheHeadersMiddleware` therefore sets on every response below
:data:`PRIVATE_PREFIXES`, errors included:

- ``Cache-Control: no-store``, replacing any value a route set, so no
  cache keeps an answer and a browser does not show one after sign-out;
- ``Vary: Cookie``, added to the response's own ``Vary`` values, for a
  cache that stores the answer anyway.

Other paths (the SPA, its assets, ``/config.js``, ``/healthz``,
``/openapi.json``) keep their own headers. The middleware is plain
ASGI and rewrites only the response start message: request and
response bodies, streamed ones included, pass through untouched.

A crash that no exception handler catches is answered by Starlette's
outermost error middleware, outside this one, with a bare 500 that
carries no caller data and that caches do not store by default.

Public API: :data:`PRIVATE_PREFIXES`, :data:`NO_STORE`,
:func:`is_below`, :class:`CacheHeadersMiddleware`.
"""

from collections.abc import Iterable

from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = [
    "NO_STORE",
    "PRIVATE_PREFIXES",
    "CacheHeadersMiddleware",
    "is_below",
]

#: Path prefixes whose answers depend on the session cookie.
PRIVATE_PREFIXES = ("/api", "/auth")

NO_STORE = "no-store"

_CACHE_CONTROL = b"cache-control"
_VARY = b"vary"
_COOKIE = b"Cookie"


def is_below(path: str, prefixes: Iterable[str]) -> bool:
    """
    Tell whether *path* is one of *prefixes* or below one of them.

    :param path: The request path.
    :param prefixes: Path prefixes without a trailing slash.
    :returns: Whether it matches.
    """
    return any(path == p or path.startswith(f"{p}/") for p in prefixes)


def _vary_values(headers: Iterable[tuple[bytes, bytes]]) -> list[bytes]:
    """
    Collect the ``Vary`` values of a response, plus ``Cookie``.

    :param headers: The response's raw headers.
    :returns: Its values in order, ``Cookie`` added once.
    """
    values = [
        part.strip()
        for name, value in headers
        if name.lower() == _VARY
        for part in value.split(b",")
        if part.strip()
    ]
    if not any(value.lower() == _COOKIE.lower() for value in values):
        values.append(_COOKIE)
    return values


def _private_headers(
    headers: Iterable[tuple[bytes, bytes]],
) -> list[tuple[bytes, bytes]]:
    """
    Make raw response headers uncacheable and varying by cookie.

    :param headers: The response's raw headers.
    :returns: The other headers unchanged, then ``Cache-Control:
        no-store`` and one ``Vary`` that includes ``Cookie``.
    """
    original = list(headers)
    kept = [
        (name, value)
        for name, value in original
        if name.lower() not in (_CACHE_CONTROL, _VARY)
    ]
    vary = b", ".join(_vary_values(original))
    return [*kept, (_CACHE_CONTROL, NO_STORE.encode()), (_VARY, vary)]


class CacheHeadersMiddleware:
    """
    Keep answers below :data:`PRIVATE_PREFIXES` out of every cache.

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
        Pass the request through, rewriting the response's headers.

        :param scope: ASGI scope.
        :param receive: ASGI receive channel.
        :param send: ASGI send channel.
        """
        if scope["type"] != "http" or not is_below(
            scope["path"], PRIVATE_PREFIXES
        ):
            await self.app(scope, receive, send)
            return

        async def send_private(message: Message) -> None:
            """
            Rewrite the headers of the response start message.

            :param message: An outgoing ASGI message.
            """
            if message["type"] == "http.response.start":
                message["headers"] = _private_headers(
                    message.get("headers", [])
                )
            await send(message)

        await self.app(scope, receive, send_private)
