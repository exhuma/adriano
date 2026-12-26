"""
Poll a namespace inline, on the ingest runner's code path.

The web never polls: "Poll now" only queues a job for the namespace's
runner. Tests that need fresh content run one job here, the way
``adriano poll`` does (:mod:`app.cli.poll`), without a runner process.
"""

import uuid
from pathlib import Path

from app.catalog_config import CatalogConfig
from app.composition import build_store_provider
from app.config import Settings
from app.runner_composition import (
    job_context,
    load_runner_catalog,
    new_instance_id,
)
from app.services.ingest_jobs import JobResult, poll_once
from app.services.polling import PollingService
from app.services.registrations import IngestScope, sync_registrations
from app.storage.port import ChangeTokenEntry
from app.storage.postgres.store import PostgresStoreProvider


def poll_now(
    settings: Settings, namespace: str, source_id: str | None = None
) -> JobResult:
    """
    Sync a namespace and run one poll job of it now.

    :param settings: Settings of the app under test (catalog file and
        database).
    :param namespace: The namespace to poll.
    :param source_id: The registration to poll, ``None`` for all.
    :returns: The finished job and the poll outcomes.
    """
    provider = build_store_provider(settings)
    config = load_runner_catalog(settings, namespace)
    context = job_context(provider, config, namespace, new_instance_id())
    return poll_once(context, source_id)


def adr(title: str, adr_uuid: uuid.UUID | None = None) -> str:
    """
    Build a valid ADR document.

    :param title: Title.
    :param adr_uuid: Its UUID; default: a fresh one (a new ADR).
    :returns: The text.
    """
    adr_uuid = adr_uuid or uuid.uuid4()
    return f"---\nuuid: {adr_uuid}\ntitle: {title}\n---\nBody.\n"


def write(path: Path, text: str) -> None:
    """
    Write a file, creating parent directories as needed.

    :param path: File path.
    :param text: Content.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def service(
    provider: PostgresStoreProvider,
    config: CatalogConfig,
    namespace: str = "test",
) -> PollingService:
    """
    Sync registrations and build the service of one namespace.

    :param provider: Store provider.
    :param config: Configuration.
    :param namespace: The namespace to poll.
    :returns: The service.
    """
    effective = sync_registrations(provider, config)
    assert effective is not None
    scope = IngestScope.of(effective, namespace)
    return PollingService(provider, scope, concurrency=2)


def tokens(
    provider: PostgresStoreProvider, source_id: str = "one"
) -> dict[tuple[str, str], ChangeTokenEntry]:
    """
    Read stored published rows of a registration.

    :param provider: Store provider.
    :param source_id: Registration id.
    :returns: Entries by ``(project, path)``.
    """
    with provider.unit_of_work() as store:
        entries = store.list_change_tokens(source_id)
    return {(e.project, e.path): e for e in entries}
