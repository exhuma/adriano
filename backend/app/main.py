"""Application factory for the adriano backend.

The FastAPI application is always built through :func:`create_app`.
Routers, middleware, and exception handlers are registered inside the
factory; nothing is registered at import time outside of it.

The lifespan loads ``catalog.yaml`` and syncs source registrations
(:func:`app.composition.start_catalog`). Startup never fails because of
the configuration or the database: problems are logged and reported by
``/healthz``. The exceptions are the sign-in and the outbound TLS
context (:mod:`app.tls`): :func:`create_app` builds both, so an
incomplete sign-in configuration or an unloadable
``ADRIANO_EXTRA_CA_CERTS`` entry stops every worker at startup.

Authentication: every ``/api/v1`` route needs a signed-in caller
(:mod:`app.auth`), except the read routes, which answer visitors at the
published level of the public namespaces (ADR 0028,
:mod:`app.auth.deps`), and candidate
intake (``/api/v1/candidates``), which accepts only per-registration CI
push tokens (:mod:`app.auth.push`); ``/healthz`` and the OpenAPI
schema/docs (``/openapi.json``, ``/api/docs``) are public -- they
expose no record data or secrets. The routes below ``/auth`` are those
of the ``turnstile`` library (:mod:`app.auth.sign_in`).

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

from app.auth.sign_in import build_sign_in
from app.composition import start_catalog
from app.config import Settings, get_settings
from app.errors import register_handlers
from app.http_headers import CacheHeadersMiddleware
from app.nul_bytes import NulBytesMiddleware
from app.routers import (
    candidates,
    decisions,
    facets,
    health,
    me,
    not_indexed,
    poll_jobs,
    records,
    sources,
)
from app.tls import ssl_context_from_settings
from app.web import mount_spa


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """
    Load the catalog configuration and sync registrations at startup.

    Settings come from the ``get_settings`` dependency, honouring a
    dependency override (used by tests).

    :param app: The application.
    :returns: An async context manager spanning the app lifetime.
    """
    settings_factory = app.dependency_overrides.get(get_settings, get_settings)
    app.state.catalog = start_catalog(settings_factory())
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and return the configured FastAPI application.

    :param settings: Settings of the sign-in, the SPA and the reported
        version; defaults to
        :func:`app.config.get_settings`. Request-time settings still
        come from the ``get_settings`` dependency.
    :returns: A fully configured :class:`~fastapi.FastAPI` instance
        with routers and exception handlers registered.
    :raises ConfigurationError: If the sign-in is not configured
        completely, ``static_dir`` is set but holds no ``index.html``,
        or an extra CA path cannot be loaded.
    """
    settings = settings or get_settings()
    ssl_context_from_settings(settings)
    app = FastAPI(
        title="adriano",
        version=settings.version,
        docs_url="/api/docs",
        lifespan=_lifespan,
    )

    app.include_router(health.router)
    app.state.sign_in = build_sign_in(settings)
    app.include_router(
        app.state.sign_in.router(), prefix="/auth", tags=["auth"]
    )
    app.include_router(me.router)
    app.include_router(records.router)
    app.include_router(sources.router)
    app.include_router(poll_jobs.router)
    app.include_router(facets.router)
    app.include_router(not_indexed.router)
    app.include_router(decisions.router)
    app.include_router(candidates.router)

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
