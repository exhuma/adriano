"""
Tests for the poll-job queue of the PostgreSQL store.

Enqueue deduplication (including the absorption of a single-registration
request by a pending whole-namespace job), the NOTIFY sent on commit,
claiming with ``SKIP LOCKED``, finishing, recovery and retention.
"""

import datetime
import threading
import time
import uuid

import psycopg
import pytest
from sqlalchemy import Engine, text

from app.domain.visibility import Visibility
from app.storage.port import (
    JobError,
    JobOutcome,
    PollJob,
    PollJobRequest,
    PollJobState,
    PollStatus,
    PollTrigger,
)
from app.storage.postgres.poll_jobs import POLL_JOB_CHANNEL
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING
from tests.support.jobs import DEADLINE_SECONDS, enqueue_request

LOST = JobError("runner_lost", "the runner stopped while running the job")
WEEK = datetime.timedelta(days=7)


def request(
    source_id: str | None = None,
    namespace: str = "test",
    trigger: PollTrigger = PollTrigger.API,
) -> PollJobRequest:
    """
    Build a poll-job request.

    :param source_id: Registration, ``None`` for the whole namespace.
    :param namespace: Namespace id.
    :param trigger: Who asks.
    :returns: The request.
    """
    return PollJobRequest(
        namespace=namespace,
        source_id=source_id,
        trigger=trigger,
        requested_by_display="Ada",
    )


def claim(
    provider: PostgresStoreProvider, namespace: str = "test"
) -> PollJob | None:
    """
    Claim the next job of a namespace in a unit of work of its own.

    :param provider: Store provider.
    :param namespace: The runner's namespace.
    :returns: The claimed job.
    """
    with provider.unit_of_work() as store:
        return store.claim_next_poll_job(namespace, "runner-1")


def finish(provider: PostgresStoreProvider, job: PollJob) -> PollJob:
    """
    Finish a running job as done, with an empty outcome.

    :param provider: Store provider.
    :param job: The running job.
    :returns: The finished job.
    """
    with provider.unit_of_work() as store:
        return store.finish_poll_job(job.id, (), None)


def test_enqueue_stores_a_pending_job(provider: PostgresStoreProvider) -> None:
    """Ensure an enqueued job is pending with its requester's name only."""
    job = enqueue_request(provider, request("central"))

    assert (job.namespace, job.source_id, job.trigger) == (
        "test",
        "central",
        PollTrigger.API,
    )
    assert job.state is PollJobState.PENDING
    assert job.requested_by_display == "Ada"
    assert (job.started_at, job.finished_at, job.runner_id) == (None,) * 3
    assert (job.outcome, job.error) == ((), None)


@pytest.mark.parametrize("source_id", [None, "central"])
def test_enqueue_reuses_the_pending_job_of_the_same_scope(
    provider: PostgresStoreProvider, source_id: str | None
) -> None:
    """Ensure a second request for a pending scope gets the same job."""
    first = enqueue_request(provider, request(source_id))

    second = enqueue_request(
        provider, request(source_id, trigger=PollTrigger.CLI)
    )

    assert second.id == first.id
    assert second.trigger is PollTrigger.API


def test_pending_whole_namespace_job_absorbs_a_source_request(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a single-source request gets the pending namespace job."""
    whole = enqueue_request(provider, request(None))

    absorbed = enqueue_request(provider, request("central"))

    assert absorbed.id == whole.id
    assert absorbed.source_id is None


def test_pending_source_job_does_not_absorb_a_namespace_request(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a whole-namespace request is not covered by one source."""
    single = enqueue_request(provider, request("central"))

    whole = enqueue_request(provider, request(None))

    assert whole.id != single.id
    assert whole.source_id is None


def test_enqueue_after_a_claim_creates_a_new_job(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a running job does not swallow the next request."""
    first = enqueue_request(provider, request(None))
    claim(provider)

    second = enqueue_request(provider, request(None))

    assert second.id != first.id
    assert second.state is PollJobState.PENDING


def test_enqueue_dedupes_per_namespace(provider: PostgresStoreProvider) -> None:
    """Ensure the same scope in two namespaces gives two jobs."""
    here = enqueue_request(provider, request(None, namespace="test"))

    there = enqueue_request(provider, request(None, namespace="second"))

    assert here.id != there.id


def test_enqueue_notifies_on_commit_only(
    provider: PostgresStoreProvider, listener: psycopg.Connection
) -> None:
    """Ensure NOTIFY carries the namespace and waits for the commit."""
    with provider.unit_of_work() as store:
        store.enqueue_poll_job(request(None))
        before_commit = list(listener.notifies(timeout=0))

    delivered = list(listener.notifies(timeout=DEADLINE_SECONDS, stop_after=1))

    assert before_commit == []
    assert [(n.channel, n.payload) for n in delivered] == [
        (POLL_JOB_CHANNEL, "test")
    ]


def test_rolled_back_enqueue_notifies_nobody(
    provider: PostgresStoreProvider, listener: psycopg.Connection
) -> None:
    """Ensure a rolled-back enqueue sends no notification."""
    with pytest.raises(RuntimeError), provider.unit_of_work() as store:
        store.enqueue_poll_job(request(None))
        raise RuntimeError("roll back")
    marker = enqueue_request(provider, request(None, namespace="second"))

    delivered = list(listener.notifies(timeout=DEADLINE_SECONDS, stop_after=1))

    assert [n.payload for n in delivered] == [marker.namespace]


def test_claim_takes_the_oldest_pending_job(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure jobs are claimed in request order and marked running."""
    older = enqueue_request(provider, request("central"))
    enqueue_request(provider, request("other"))

    claimed = claim(provider)

    assert claimed is not None
    assert claimed.id == older.id
    assert claimed.state is PollJobState.RUNNING
    assert claimed.runner_id == "runner-1"
    assert claimed.started_at is not None


def test_two_claimers_never_get_the_same_job(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a job being claimed is skipped, not waited for."""
    first = enqueue_request(provider, request("central"))
    second = enqueue_request(provider, request("other"))

    with provider.unit_of_work() as one, provider.unit_of_work() as two:
        claimed_one = one.claim_next_poll_job("test", "runner-1")
        claimed_two = two.claim_next_poll_job("test", "runner-2")
    nothing_left = claim(provider)

    assert claimed_one is not None and claimed_two is not None
    assert {claimed_one.id, claimed_two.id} == {first.id, second.id}
    assert nothing_left is None


def test_runner_never_claims_another_namespace_job(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure the claim only looks at the runner's own namespace."""
    theirs = enqueue_request(provider, request(None, namespace="second"))

    mine = claim(provider, "test")

    assert mine is None
    with provider.unit_of_work() as store:
        job = store.get_poll_job(theirs.id, visibility=EVERYTHING)
    assert job is not None and job.state is PollJobState.PENDING


def test_claim_by_id_takes_only_a_pending_job(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a job can be claimed by id once."""
    job = enqueue_request(provider, request(None))

    with provider.unit_of_work() as store:
        claimed = store.claim_poll_job(job.id, "cli-1")
        again = store.claim_poll_job(job.id, "cli-2")

    assert claimed is not None and claimed.runner_id == "cli-1"
    assert again is None


def test_finish_records_outcome_or_error(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a job ends done with its outcome, or failed with an error."""
    enqueue_request(provider, request("central"))
    enqueue_request(provider, request("other"))
    done_job, failed_job = claim(provider), claim(provider)
    assert done_job is not None and failed_job is not None
    run_id = uuid.uuid4()
    outcome = (JobOutcome("central", PollStatus.PARTIAL, run_id),)

    with provider.unit_of_work() as store:
        done = store.finish_poll_job(done_job.id, outcome, None)
        failed = store.finish_poll_job(failed_job.id, (), LOST)

    assert (done.state, done.outcome, done.error) == (
        PollJobState.DONE,
        outcome,
        None,
    )
    assert (failed.state, failed.error) == (PollJobState.FAILED, LOST)
    assert done.finished_at is not None


def test_finish_refuses_a_job_that_is_not_running(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure only a running job can be finished."""
    job = enqueue_request(provider, request(None))

    with pytest.raises(LookupError), provider.unit_of_work() as store:
        store.finish_poll_job(job.id, (), None)


def test_fail_running_jobs_stays_in_its_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure recovery fails only the namespace's running jobs."""
    enqueue_request(provider, request(None, namespace="test"))
    enqueue_request(provider, request(None, namespace="second"))
    mine, theirs = claim(provider, "test"), claim(provider, "second")
    waiting = enqueue_request(provider, request(None, namespace="test"))
    assert mine is not None and theirs is not None

    with provider.unit_of_work() as store:
        failed = store.fail_running_poll_jobs("test", LOST)
        states = {
            job.id: (job.state, job.error)
            for job in store.list_poll_jobs(10, visibility=EVERYTHING)
        }

    assert failed == 1
    assert states[mine.id] == (PollJobState.FAILED, LOST)
    assert states[theirs.id] == (PollJobState.RUNNING, None)
    assert states[waiting.id] == (PollJobState.PENDING, None)


def hold(provider: PostgresStoreProvider, job: PollJob, runner_id: str) -> bool:
    """
    Hold a job in a unit of work of its own.

    :param provider: Store provider.
    :param job: The job.
    :param runner_id: The process that asks.
    :returns: Whether it holds the job.
    """
    with provider.unit_of_work() as store:
        return store.hold_poll_job(job.id, runner_id)


def test_hold_needs_a_running_job_of_the_caller(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure only the claimer of a running job holds it."""
    pending = enqueue_request(provider, request(None))
    assert hold(provider, pending, "runner-1") is False
    running = claim(provider)
    assert running is not None

    assert hold(provider, running, "runner-1") is True
    assert hold(provider, running, "runner-2") is False
    with provider.unit_of_work() as store:
        store.fail_running_poll_jobs("test", LOST)
    assert hold(provider, running, "runner-1") is False


def wait_for_a_lock_wait(engine: Engine) -> None:
    """
    Wait until a session of the test database waits for a lock.

    :param engine: Migrated engine.
    :raises AssertionError: If none does before the deadline.
    """
    deadline = time.monotonic() + DEADLINE_SECONDS
    query = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    while time.monotonic() < deadline:
        with engine.connect() as connection:
            if connection.execute(query).one()[0]:
                return
    raise AssertionError("no session waits for a lock")


def test_recovery_waits_for_a_unit_of_work_that_holds_the_job(
    provider: PostgresStoreProvider, engine: Engine
) -> None:
    """Ensure a held job is failed only after its writes committed."""
    enqueue_request(provider, request(None))
    job = claim(provider)
    assert job is not None
    failed: list[int] = []

    def recover() -> None:
        with provider.unit_of_work() as store:
            failed.append(store.fail_running_poll_jobs("test", LOST))

    with provider.unit_of_work() as store:
        assert store.hold_poll_job(job.id, "runner-1") is True
        recovery = threading.Thread(target=recover)
        recovery.start()
        wait_for_a_lock_wait(engine)
        assert failed == []
    recovery.join(DEADLINE_SECONDS)

    assert failed == [1]
    assert hold(provider, job, "runner-1") is False


def backdate(engine: Engine, job: PollJob, days: int) -> None:
    """
    Move a job's request and finish times back.

    :param engine: Migrated engine.
    :param job: The job.
    :param days: How many days back.
    """
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE poll_job SET requested_at = requested_at - "
                "make_interval(days => :days), finished_at = finished_at - "
                "make_interval(days => :days) WHERE id = :id"
            ),
            {"days": days, "id": job.id},
        )


def test_prune_deletes_only_old_finished_jobs(
    engine: Engine, provider: PostgresStoreProvider
) -> None:
    """Ensure retention keeps recent, pending and other-namespace jobs."""
    jobs = []
    for namespace, source in [
        ("test", "old"),
        ("test", "recent"),
        ("second", "old"),
    ]:
        enqueue_request(provider, request(source, namespace=namespace))
        claimed = claim(provider, namespace)
        assert claimed is not None
        jobs.append(finish(provider, claimed))
    pending = enqueue_request(provider, request(None))
    backdate(engine, jobs[0], 8)
    backdate(engine, jobs[1], 6)
    backdate(engine, jobs[2], 8)
    backdate(engine, pending, 30)

    with provider.unit_of_work() as store:
        deleted = store.prune_poll_jobs("test", WEEK)
        left = {
            job.id for job in store.list_poll_jobs(10, visibility=EVERYTHING)
        }

    assert deleted == 1
    assert left == {jobs[1].id, jobs[2].id, pending.id}


def test_reads_hide_jobs_of_hidden_namespaces(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure get and list only return jobs the caller sees fully."""
    hidden = enqueue_request(provider, request(None, namespace="second"))
    visible = enqueue_request(provider, request(None, namespace="test"))
    only_test = Visibility.internal(["test"])
    published_only = Visibility(published=frozenset({"second"}))

    with provider.unit_of_work() as store:
        got_hidden = store.get_poll_job(hidden.id, visibility=only_test)
        got_published = store.get_poll_job(hidden.id, visibility=published_only)
        listed = store.list_poll_jobs(10, visibility=only_test)

    assert got_hidden is None and got_published is None
    assert [job.id for job in listed] == [visible.id]


def test_list_returns_the_newest_jobs_of_each_namespace(
    engine: Engine, provider: PostgresStoreProvider
) -> None:
    """Ensure the per-namespace limit keeps the newest jobs."""
    test_jobs = [enqueue_request(provider, request(f"s{i}")) for i in range(3)]
    for age, job in zip((3, 2, 1), test_jobs, strict=True):
        backdate(engine, job, age)
    other = enqueue_request(provider, request(None, namespace="second"))

    with provider.unit_of_work() as store:
        listed = store.list_poll_jobs(2, visibility=EVERYTHING)

    assert [job.id for job in listed] == [
        other.id,
        test_jobs[2].id,
        test_jobs[1].id,
    ]
