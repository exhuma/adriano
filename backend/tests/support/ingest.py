"""
Poll a namespace inline, on the ingest runner's code path.

The web never polls: "Poll now" only queues a job for the namespace's
runner. Tests that need fresh content run one job here, the way
``adriano poll`` does (:mod:`app.cli.poll`), without a runner process.
"""

from app.composition import build_store_provider
from app.config import Settings
from app.runner_composition import job_context, load_runner_catalog
from app.services.ingest_jobs import JobResult, poll_once
from app.services.registrations import sync_namespace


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
    scope = sync_namespace(provider, config, namespace)
    return poll_once(job_context(provider, scope), source_id)
