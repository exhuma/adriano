"""
Cache headers of the API and sign-in responses.

What ``/api/`` and ``/auth/`` answer depends on who asks, which the
session cookie or the bearer token of an agent says: one URL shows a
signed-out visitor the public namespaces and a signed-in user what they
may read (ADR 0028).
:class:`CacheHeadersMiddleware` therefore sets on every response below
:data:`PRIVATE_PREFIXES`, errors included:

- ``Cache-Control: no-store``, replacing any value a route set, so no
  cache keeps an answer and a browser does not show one after sign-out;
- ``Vary: Cookie, Authorization``, added to the response's own ``Vary``
  values, for a cache that stores the answer anyway.

Other paths (the SPA, its assets, ``/config.js``, ``/healthz``,
``/openapi.json``) keep their own headers. The middleware is plain
ASGI and rewrites only the response start message: request and
response bodies, streamed ones included, pass through untouched.

A crash that no exception handler catches is answered by Starlette's
outermost error middleware, outside this one, with a bare 500 that
carries no caller data and that caches do not store by default.
"""

from collections.abc import Iterable

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = [
    "NO_STORE",
    "PRIVATE_PREFIXES",
    "CacheHeadersMiddleware",
    "is_below",
]

#: Path prefixes whose answers depend on who asks.
PRIVATE_PREFIXES = ("/api", "/auth")

NO_STORE = "no-store"


def is_below(path: str, prefixes: Iterable[str]) -> bool:
    """
    Tell whether *path* is one of *prefixes* or below one of them.

    :param path: The request path.
    :param prefixes: Path prefixes without a trailing slash.
    :returns: Whether it matches.
    """
    return any(path == p or path.startswith(f"{p}/") for p in prefixes)


def _vary_tokens(headers: MutableHeaders) -> set[str]:
    """
    Collect the lower-cased ``Vary`` tokens of a response.

    :param headers: The response's headers.
    :returns: Every token of every ``Vary`` header.
    """
    return {
        token.strip().lower()
        for value in headers.getlist("vary")
        for token in value.split(",")
    }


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
                headers = MutableHeaders(scope=message)
                headers["cache-control"] = NO_STORE
                present = _vary_tokens(headers)
                for name in ("Cookie", "Authorization"):
                    if name.lower() not in present:
                        headers.add_vary_header(name)
            await send(message)

        await self.app(scope, receive, send_private)
