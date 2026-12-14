"""Application factory for the adriano backend.

The FastAPI application is always built through :func:`create_app`.
Routers, middleware, and exception handlers are registered inside the
factory; nothing is registered at import time outside of it.

The lifespan loads ``catalog.yaml`` and syncs source registrations
(:func:`app.composition.start_catalog`). Startup never fails because of
the configuration or the database: problems are logged and reported by
``/healthz``. The one exception is the outbound TLS context
(:mod:`app.tls`): :func:`create_app` builds it, so an unloadable
``ADRIANO_EXTRA_CA_CERTS`` entry stops every worker at startup instead
of failing the first sign-in or poll.

Authentication: every ``/api/v1`` route requires the session cookie
(:mod:`app.auth`, Backend-for-Frontend), except the read routes, which
answer ``GET`` requests without a session at the published level of the
public namespaces (ADR 0028, :mod:`app.auth.deps`), and candidate
intake (``/api/v1/candidates``), which accepts only per-registration CI
push tokens (:mod:`app.auth.push`); ``/healthz`` and the OpenAPI
schema/docs (``/openapi.json``, ``/api/docs``) are public -- they
expose no record data or secrets. The sign-in routes (``/auth/login``,
``/auth/callback``, ``/auth/session``, ``/auth/logout``;
:mod:`app.routers.auth`) are always mounted. The dev-only
``/auth/dev`` router is imported and mounted only when
``ADRIANO_DEV_AUTH_ENABLED`` is true and ``ADRIANO_DEV_SHARED_SECRET``
is set (see ``module-dev-auth-bypass``).

Every response under ``/api/`` and ``/auth/``, errors included, carries
``Cache-Control: no-store`` and ``Vary: Cookie``
(:class:`app.http_headers.CacheHeadersMiddleware`): what they answer
depends on the session cookie. A request with a NUL character in its
path or a query parameter is refused before any route
(:class:`app.nul_bytes.NulBytesMiddleware`), inside the cache headers.

When ``ADRIANO_STATIC_DIR`` is set, the same process also serves the
built SPA, its ``/config.js`` and the security headers
(:func:`app.web.mount_spa`), registered after every API router so the
API keeps precedence.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth.status import AuthStatus, auth_status
from app.composition import start_catalog
from app.config import Settings, get_settings
from app.errors import register_handlers
from app.http_headers import CacheHeadersMiddleware
from app.nul_bytes import NulBytesMiddleware
from app.routers import (
    auth,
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

logger = logging.getLogger(__name__)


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


def _mount_dev_auth(app: FastAPI, settings: Settings) -> None:
    """
    Mount the dev router (login, roles) only when it is enabled.

    :param app: The application under construction.
    :param settings: Application settings.
    """
    if not settings.dev_auth_enabled:
        return
    if not settings.dev_shared_secret:
        logger.error(
            "ADRIANO_DEV_AUTH_ENABLED is true but ADRIANO_DEV_SHARED_SECRET "
            "is not set: /auth/dev is NOT mounted"
        )
        return
    # Imported and mounted ONLY here, so /auth/dev/* is a plain 404
    # whenever dev auth is disabled.
    from app.routers import auth_dev

    app.include_router(auth_dev.router)
    logger.warning(
        "DEV AUTH ENABLED: /auth/dev/login and /auth/dev/roles are "
        "mounted; the login route signs anyone in as any identity. "
        "Never enable ADRIANO_DEV_AUTH_ENABLED in production."
    )


def _log_auth_status(settings: Settings) -> None:
    """
    Log which sign-in mechanisms are active.

    :param settings: Application settings.
    """
    status = auth_status(settings)
    if status is AuthStatus.UNCONFIGURED:
        logger.error(
            "authentication is not configured: every /api/v1 route "
            "answers 503; set ADRIANO_OIDC_AUTHORITY"
        )
    elif status is not AuthStatus.OIDC:
        logger.warning(
            "dev auth is active: dev sessions are accepted. "
            "ADRIANO_DEV_AUTH_ENABLED and ADRIANO_DEV_SHARED_SECRET must be "
            "unset in production."
        )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and return the configured FastAPI application.

    :param settings: Settings deciding which routers are mounted (dev
        auth, SPA) and the reported version; defaults to
        :func:`app.config.get_settings`. Request-time settings still
        come from the ``get_settings`` dependency.
    :returns: A fully configured :class:`~fastapi.FastAPI` instance
        with routers and exception handlers registered.
    :raises ConfigurationError: If ``static_dir`` is set but holds no
        ``index.html``, or an extra CA path cannot be loaded.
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
    app.include_router(auth.router)
    app.include_router(me.router)
    app.include_router(records.router)
    app.include_router(sources.router)
    app.include_router(poll_jobs.router)
    app.include_router(facets.router)
    app.include_router(not_indexed.router)
    app.include_router(decisions.router)
    app.include_router(candidates.router)
    _mount_dev_auth(app, settings)
    _log_auth_status(settings)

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
