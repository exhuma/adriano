"""Application factory for the adriano backend.

The FastAPI application is always built through :func:`create_app`.
Routers, middleware, and exception handlers are registered inside the
factory; nothing is registered at import time outside of it.

Startup fails if the sign-in is not configured completely or the
configuration of the built-in runner is wrong, so every worker stops
there. The lifespan runs the built-in runner (:mod:`app.spaces.runners`).

Who may call what: the read routes answer visitors at the published level
of the public spaces (ADR 0028, :mod:`app.auth.deps`); every other route
below ``/api/v1`` needs a signed-in caller, except candidate intake
(``/api/v1/candidates``), which accepts only the push tokens of a source
(:mod:`app.services.intake`). Runners use the interface below
``/api/runner`` with tokens of their own. ``/healthz`` and the OpenAPI
schema/docs (``/openapi.json``, ``/api/docs``) are public: they expose no
record data or secrets. The routes below ``/auth`` are those of the
``turnstile`` library (:mod:`app.auth.sign_in`).

Every response under ``/api/`` and ``/auth/``, errors included, carries
``Cache-Control: no-store`` and ``Vary: Cookie, Authorization``
(:class:`app.http_headers.CacheHeadersMiddleware`): what they answer
depends on who asks. A request with a NUL character in its
path or a query parameter is refused before any route
(:class:`app.nul_bytes.NulBytesMiddleware`), inside the cache headers.

When ``ADRIANO_STATIC_DIR`` is set, the same process also serves the
built SPA, its ``/config.js`` and the security headers
(:func:`app.web.mount_spa`), registered after every API router so the
API keeps precedence.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from purveyor.cipher import Cipher
from purveyor.web import runner_router

from app.auth.sign_in import build_sign_in
from app.config import Settings, get_settings
from app.database import get_sessions
from app.errors import RUNNER_PREFIX, register_handlers
from app.http_headers import CacheHeadersMiddleware
from app.keys import derived_key
from app.logs import configure_logging
from app.nul_bytes import NulBytesMiddleware
from app.routers import (
    candidates,
    decisions,
    facets,
    health,
    me,
    not_indexed,
    records,
    runners,
    sources,
    spaces,
)
from app.spaces.runners import built_in_runner, runner_api
from app.web import mount_spa

_ROUTERS = (
    health,
    me,
    spaces,
    sources,
    runners,
    records,
    facets,
    not_indexed,
    decisions,
    candidates,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and return the configured FastAPI application.

    :param settings: Settings of the sign-in, the runners, the SPA and
        the reported version; defaults to
        :func:`app.config.get_settings`. Request-time settings still
        come from the ``get_settings`` dependency.
    :returns: A fully configured :class:`~fastapi.FastAPI` instance
        with routers and exception handlers registered.
    :raises ConfigurationError: If the sign-in is not configured
        completely, or ``static_dir`` is set but holds no
        ``index.html``.
    """
    settings = settings or get_settings()
    sign_in = build_sign_in(settings)
    cipher = Cipher(derived_key(settings, "purveyor"))
    sessions = get_sessions(settings)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        """
        Write the log, and run the built-in runner while the app runs.

        :param _app: The application.
        :returns: An async context manager spanning the app lifetime.
        """
        configure_logging()
        with built_in_runner(settings, sessions, cipher):
            yield

    app = FastAPI(
        title="adriano",
        version=settings.version,
        docs_url="/api/docs",
        lifespan=_lifespan,
    )
    app.state.sign_in = sign_in
    app.state.source_cipher = cipher
    app.include_router(sign_in.router(), prefix="/auth", tags=["auth"])
    app.include_router(
        runner_router(runner_api(sessions, cipher)), prefix=RUNNER_PREFIX
    )
    for module in _ROUTERS:
        app.include_router(module.router)
    register_handlers(app)
    # Middleware runs LIFO: the last one added is the outermost. The
    # NUL check answers itself, so it must stay inside the cache
    # headers to get them. The cache headers only rewrite the response
    # start, so their place among the others does not matter.
    app.add_middleware(NulBytesMiddleware)
    app.add_middleware(CacheHeadersMiddleware)
    if settings.static_dir is not None:
        mount_spa(app, settings)

    return app


app = create_app()
