"""
Operator-triggered polls (``POST /api/v1/sources[/{id}]/poll``).

:func:`select_poll_targets` validates the request up front (so the HTTP
layer can answer 403/404/409 before accepting); :func:`run_polls` then runs
one :class:`~app.services.polling.PollingService` per namespace of the
targets to completion. It is **blocking** (the polling service makes
synchronous database calls) and is meant to run in a worker thread,
e.g. as a FastAPI background task of a plain ``def``; it starts its own
event loop with :func:`asyncio.run`.

A poll of everything covers the namespaces the caller operates. A poll
of one registration needs ``operate`` on its namespace: a caller who can
neither read nor operate it gets the same 404 as for an unknown id, one
who can only read it gets 403.

Concurrency: each registration's write phase takes the per-registration
advisory lock, so a triggered poll that overlaps a running one (cron,
CLI or another trigger) waits for the lock and then applies its own
consistent result. Progress and outcome are visible through
``GET /api/v1/sources`` (``last_attempt_at``, ``last_status``).

Public API: :func:`select_poll_targets`, :func:`run_polls`.
"""

import asyncio
import logging
from collections.abc import Sequence

from app.auth.access import CallerAccess
from app.catalog_config import CatalogConfig, SourceRegistration
from app.domain.frontmatter import JsonValue
from app.errors import ConflictError, ForbiddenError, UnknownOrHiddenError
from app.services.polling import PollingService
from app.services.registrations import IngestScope
from app.storage.port import CatalogStoreProvider

__all__ = ["run_polls", "select_poll_targets"]

logger = logging.getLogger(__name__)


def _operated_source(
    config: CatalogConfig, source_id: str, access: CallerAccess
) -> SourceRegistration:
    """
    Find a registration the caller may poll.

    :param config: Loaded configuration.
    :param source_id: Registration id.
    :param access: What the caller may read and operate.
    :returns: The registration.
    :raises UnknownOrHiddenError: If it is not configured, or the
        caller can neither read nor operate its namespace (same answer).
    :raises ForbiddenError: If the caller can only read its namespace.
    """
    source = config.get_source(source_id)
    if source is None or source.namespace not in access.namespaces:
        raise UnknownOrHiddenError(
            f"no source registration {source_id!r}", code="unknown_source"
        )
    if not access.can_operate(source.namespace):
        raise ForbiddenError(
            "the 'operate' permission on this namespace is required; ask "
            "an administrator for a role that grants it",
            code="permission_required",
        )
    return source


def select_poll_targets(
    config: CatalogConfig, source_id: str | None, access: CallerAccess
) -> list[str]:
    """
    Resolve which registrations a poll request covers.

    :param config: Loaded configuration.
    :param source_id: One registration id, or ``None`` for every
        registration of the namespaces the caller operates.
    :param access: What the caller may read and operate.
    :returns: Pollable registration ids, in configuration order.
    :raises UnknownOrHiddenError: If *source_id* is not configured or
        hidden from the caller.
    :raises ForbiddenError: If the caller may read but not operate the
        namespace of *source_id*.
    :raises ConflictError: If nothing requested can be polled
        (disabled registration, push-only intake, or no pollable
        registration at all).
    """
    if source_id is None:
        targets = [
            s.id
            for s in config.sources
            if s.pollable and access.can_operate(s.namespace)
        ]
        if not targets:
            raise ConflictError(
                "nothing to poll: no enabled registration you operate has "
                "poll intake",
                code="not_pollable",
            )
        return targets
    source = _operated_source(config, source_id, access)
    if not source.pollable:
        reason = source.config_error or "poll intake is not enabled"
        raise ConflictError(
            f"source {source_id!r} cannot be polled: {reason}",
            code="not_pollable",
        )
    return [source_id]


async def _poll(
    provider: CatalogStoreProvider,
    config: CatalogConfig,
    source_ids: Sequence[str],
    trigger: JsonValue,
) -> None:
    """
    Poll each registration in turn, one service per namespace.

    :param provider: Storage provider.
    :param config: The effective configuration.
    :param source_ids: Configured registration ids.
    :param trigger: Who triggered the poll (stored with the run).
    """
    by_namespace: dict[str, list[str]] = {}
    for source in config.sources:
        if source.id in source_ids:
            by_namespace.setdefault(source.namespace, []).append(source.id)
    for namespace, ids in by_namespace.items():
        service = PollingService(provider, IngestScope.of(config, namespace))
        for source_id in ids:
            outcome = await service.poll_source(source_id, trigger=trigger)
            logger.info("triggered poll %s: %s", source_id, outcome.status)


def run_polls(
    provider: CatalogStoreProvider,
    config: CatalogConfig,
    source_ids: Sequence[str],
    trigger: JsonValue,
) -> None:
    """
    Run the polls to completion (blocking; call from a worker thread).

    Errors are logged, never raised: the HTTP response was already
    sent, and the outcome is recorded on the registration.

    :param provider: Storage provider.
    :param config: The effective configuration.
    :param source_ids: Registration ids from :func:`select_poll_targets`.
    :param trigger: Who triggered the poll (no secrets).
    """
    try:
        asyncio.run(_poll(provider, config, source_ids, trigger))
    except Exception:
        logger.exception("triggered poll of %s failed", list(source_ids))
