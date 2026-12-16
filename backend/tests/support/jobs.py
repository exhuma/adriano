"""
Helpers for tests of poll jobs and ingest runners.

One place for what several test packages need: queueing a job, starting
a runner row, setting a heartbeat back, reading the runner rows, the
deadlines and a clock that moves only when told. Waits are bounded by
deadlines, never fixed sleeps; a stale heartbeat is set back in the
database, never waited for.
"""

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.pool import NullPool

from app.domain.visibility import Visibility
from app.services.runner_status import STALE_AFTER
from app.storage.port import (
    PollJob,
    PollJobRequest,
    PollTrigger,
    RunnerRecord,
    RunnerStart,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING

#: Upper bound for waiting on another thread; never a fixed sleep.
DEADLINE_SECONDS = 30

#: A wait long enough that only a NOTIFY can end it within the deadline.
AN_HOUR = 3600.0

#: A database nobody listens on, as a dropped connection looks.
NOWHERE_URL = "postgresql+psycopg://adriano@127.0.0.1:1/adriano"

#: The instance id of a runner started by :func:`start_runner`.
INSTANCE = "host:1:aa"


class FakeClock:
    """
    A monotonic clock that moves only when told.

    :param start: The first reading, in seconds.
    """

    def __init__(self, start: float = 1000.0) -> None:
        """
        Start at an arbitrary time.

        :param start: The first reading, in seconds.
        """
        self.now = start

    def __call__(self) -> float:
        """
        Read the time.

        :returns: Seconds.
        """
        return self.now

    def advance(self, seconds: float) -> None:
        """
        Move the clock forward.

        :param seconds: How far.
        """
        self.now += seconds


def enqueue_request(
    provider: PostgresStoreProvider, job_request: PollJobRequest
) -> PollJob:
    """
    Enqueue a job in a unit of work of its own.

    :param provider: Store provider.
    :param job_request: The request.
    :returns: The job.
    """
    with provider.unit_of_work() as store:
        return store.enqueue_poll_job(job_request)


def enqueue(
    provider: PostgresStoreProvider,
    source_id: str | None = None,
    namespace: str = "test",
    trigger: PollTrigger = PollTrigger.API,
) -> PollJob:
    """
    Request a job.

    :param provider: Store provider.
    :param source_id: Registration, ``None`` for the whole namespace.
    :param namespace: Namespace id.
    :param trigger: Who asks.
    :returns: The pending job.
    """
    return enqueue_request(
        provider,
        PollJobRequest(
            namespace=namespace, source_id=source_id, trigger=trigger
        ),
    )


def start_runner(
    provider: PostgresStoreProvider,
    namespace: str = "test",
    instance_id: str = INSTANCE,
) -> None:
    """
    Record that a runner started.

    :param provider: Store provider.
    :param namespace: Its namespace.
    :param instance_id: Its process.
    """
    with provider.unit_of_work() as store:
        store.upsert_runner(
            RunnerStart(
                namespace=namespace,
                instance_id=instance_id,
                version="1.2.3",
                poll_interval_minutes=15,
            )
        )


def backdate_heartbeat(
    engine: Engine, namespace: str, seconds: int = 300
) -> None:
    """
    Set a runner's heartbeat back, by the database clock.

    :param engine: Engine of the test database.
    :param namespace: The runner's namespace.
    :param seconds: How far back; five minutes by default.
    """
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE ingest_runner SET heartbeat_at = "
                "now() - make_interval(secs => :seconds) "
                "WHERE namespace = :namespace"
            ),
            {"seconds": seconds, "namespace": namespace},
        )


def read_runners(
    provider: PostgresStoreProvider, visibility: Visibility = EVERYTHING
) -> dict[str, RunnerRecord]:
    """
    Read the runner rows by namespace.

    :param provider: Store provider.
    :param visibility: What the caller may see.
    :returns: The rows.
    """
    with provider.unit_of_work() as store:
        rows = store.list_runners(STALE_AFTER, visibility=visibility)
    return {row.namespace: row for row in rows}


def nowhere_provider() -> PostgresStoreProvider:
    """
    Build a provider whose every unit of work fails to connect.

    The error is the ``OperationalError`` a dropped connection raises.

    :returns: The provider.
    """
    return PostgresStoreProvider(create_engine(NOWHERE_URL, poolclass=NullPool))
