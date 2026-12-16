"""
Tests for running one job on the runner's code path (``adriano poll``).

A bad request leaves no job behind; a pending job that covers the
request runs instead of a new one; an unexpected poll error fails the
job instead of escaping.
"""

from dataclasses import replace

import pytest

from app.catalog_config import CatalogConfig
from app.domain.frontmatter import JsonValue
from app.errors import ConflictError, NotFoundError
from app.runner_composition import job_context
from app.services.ingest_jobs import JobContext, poll_once
from app.services.polling import (
    Fence,
    PollingService,
    PollOutcome,
    no_fence,
)
from app.storage.port import PollJobState, PollStatus, PollTrigger
from app.storage.postgres.store import PostgresStoreProvider
from tests.services.runner.support import jobs
from tests.support.jobs import enqueue


class BrokenService(PollingService):
    """A polling service whose poll fails unexpectedly."""

    async def poll_source(
        self,
        source_id: str,
        *,
        trigger: JsonValue = None,
        fence: Fence = no_fence,
    ) -> PollOutcome:
        """
        Fail.

        :param source_id: Registration id.
        :param trigger: Who triggered the poll.
        :param fence: The job's fence.
        :raises RuntimeError: Always.
        """
        raise RuntimeError("adapter bug")


def context(
    provider: PostgresStoreProvider,
    config: CatalogConfig,
    service: type[PollingService] = PollingService,
) -> JobContext:
    """
    Sync namespace ``test`` and build its job context.

    :param provider: Store provider.
    :param config: The runner's catalog.
    :param service: The polling service class.
    :returns: The context of process ``cli-test``.
    """
    base = job_context(provider, config, "test", "cli-test")
    return replace(base, polling=service(provider, base.scope))


def test_poll_once_runs_a_cli_job_of_the_source(
    provider: PostgresStoreProvider, config: CatalogConfig
) -> None:
    """Ensure the source is polled in a finished ``cli`` job."""
    result = poll_once(context(provider, config), "one")

    job = result.job
    assert (job.trigger, job.source_id, job.state, job.runner_id) == (
        PollTrigger.CLI,
        "one",
        PollJobState.DONE,
        "cli-test",
    )
    assert [o.status for o in result.outcomes] == [PollStatus.OK]
    assert [o.status for o in job.outcome] == [PollStatus.OK]


@pytest.mark.parametrize(
    ("source_id", "error", "code"),
    [
        ("remote", NotFoundError, "source_not_found"),
        ("pushonly", ConflictError, "not_pollable"),
    ],
)
def test_poll_once_refuses_a_bad_request_without_a_job(
    provider: PostgresStoreProvider,
    config: CatalogConfig,
    source_id: str,
    error: type[Exception],
    code: str,
) -> None:
    """Ensure an unknown or unpollable source is refused up front."""
    with pytest.raises(error) as raised:
        poll_once(context(provider, config), source_id)

    assert getattr(raised.value, "code", None) == code
    assert jobs(provider) == []


def test_poll_once_runs_the_pending_job_that_covers_it(
    provider: PostgresStoreProvider, config: CatalogConfig
) -> None:
    """Ensure a pending whole-namespace job runs instead of a new one."""
    pending = enqueue(provider, None)

    job = poll_once(context(provider, config), "one").job

    assert (job.id, job.source_id, job.trigger) == (
        pending.id,
        None,
        PollTrigger.API,
    )
    assert [j.id for j in jobs(provider)] == [pending.id]


def test_unexpected_poll_error_fails_the_job(
    provider: PostgresStoreProvider, config: CatalogConfig
) -> None:
    """Ensure an adapter bug fails the job with ``internal_error``."""
    job = poll_once(context(provider, config, BrokenService), "one").job

    assert job.state is PollJobState.FAILED
    assert job.error is not None and job.error.code == "internal_error"
    assert "adapter bug" not in job.error.message
