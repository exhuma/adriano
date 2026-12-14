"""
Tests for ``GET /api/v1/sources/runners``.

The module's catalog has the pollable namespaces ``test`` (read by
``reader-a``), ``second`` and ``third``, and ``quiet``, whose only
registration is push-only. ``admin`` reads and operates everything.
Runner rows are written through the storage port; a stale heartbeat is
set back in the database, never waited for.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.storage.port import (
    JobOutcome,
    PollJobRequest,
    PollStatus,
    PollTrigger,
    RunnerStart,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import sign_in

CATALOG = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [r]}}]
namespaces:
  - {id: test, title: Test, approval_policy: global,
     access: {read: [reader-a]}}
  - {id: second, title: Second, approval_policy: global}
  - {id: third, title: Third, approval_policy: global}
  - {id: quiet, title: Quiet, approval_policy: global}
sources:
  - {id: central, namespace: test, type: filesystem, root: ./r,
     published_ref: local}
  - {id: remote, namespace: second, type: filesystem, root: ./r,
     published_ref: local}
  - {id: far, namespace: third, type: filesystem, root: ./r,
     published_ref: local}
  - {id: letters, namespace: quiet, type: filesystem, root: ./r,
     published_ref: local, intake: [push]}
access: {read: [admin], operate: [admin]}
"""

#: The instance id of every seeded runner: never part of an answer.
INSTANCE = "INSTANCE-host:1:abc"


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    """
    Write the module's catalog.

    :param tmp_path: Pytest temporary directory.
    :returns: The file path.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(CATALOG, encoding="utf-8")
    return path


def start_runner(provider: PostgresStoreProvider, namespace: str) -> None:
    """
    Record a runner start of a namespace.

    :param provider: Store provider.
    :param namespace: Its namespace.
    """
    with provider.unit_of_work() as store:
        store.upsert_runner(
            RunnerStart(
                namespace=namespace,
                instance_id=INSTANCE,
                version="dev",
                poll_interval_minutes=15,
            )
        )


@pytest.fixture
def runners(provider: PostgresStoreProvider, clean_engine: Engine) -> None:
    """
    Start runners: ``test`` live, ``second`` stale, ``quiet`` stopped.

    ``third`` has none.

    :param provider: Store provider.
    :param clean_engine: Engine of the same database.
    """
    for namespace in ("test", "second", "quiet"):
        start_runner(provider, namespace)
    with provider.unit_of_work() as store:
        store.stop_runner("quiet", INSTANCE)
    with clean_engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE ingest_runner SET heartbeat_at = "
                "now() - interval '5 minutes' WHERE namespace = 'second'"
            )
        )


@pytest.mark.usefixtures("runners")
def test_states_come_from_the_heartbeats(client: TestClient) -> None:
    """Ensure each namespace reads ok, stale, none or stopped."""
    response = client.get("/api/v1/sources/runners")

    assert response.status_code == 200
    assert [
        (entry["namespace"], entry["expected"], entry["state"])
        for entry in response.json()
    ] == [
        ("test", True, "ok"),
        ("second", True, "stale"),
        ("third", True, "none"),
        ("quiet", False, "stopped"),
    ]


@pytest.mark.usefixtures("runners")
def test_runner_details_name_no_instance(client: TestClient) -> None:
    """Ensure a runner shows its schedule and activity, not its process."""
    response = client.get("/api/v1/sources/runners")

    entries = {entry["namespace"]: entry for entry in response.json()}
    assert entries["third"]["runner"] is None
    assert sorted(entries["test"]["runner"]) == [
        "activity",
        "heartbeat_at",
        "next_poll_at",
        "poll_interval_minutes",
        "started_at",
        "stopped_at",
    ]
    assert entries["test"]["runner"]["activity"] == "idle"
    assert entries["quiet"]["runner"]["stopped_at"] is not None
    assert INSTANCE not in response.text


@pytest.mark.usefixtures("runners")
def test_hidden_namespaces_are_left_out(client: TestClient) -> None:
    """Ensure a reader of ``test`` sees only its runner."""
    sign_in(client, sub="reader", roles=["reader-a"])

    response = client.get("/api/v1/sources/runners")

    assert [entry["namespace"] for entry in response.json()] == ["test"]
    assert "second" not in response.text


def run_jobs(provider: PostgresStoreProvider, count: int) -> list[str]:
    """
    Request and finish *count* whole-namespace jobs of ``test``.

    :param provider: Store provider.
    :param count: How many.
    :returns: Their ids, oldest first.
    """
    ids: list[str] = []
    request = PollJobRequest(
        namespace="test", source_id=None, trigger=PollTrigger.SCHEDULE
    )
    for _ in range(count):
        with provider.unit_of_work() as store:
            job = store.enqueue_poll_job(request)
            store.claim_poll_job(job.id, INSTANCE)
            store.finish_poll_job(
                job.id, [JobOutcome("central", PollStatus.OK, None)], None
            )
        ids.append(str(job.id))
    return ids


def test_namespace_lists_its_ten_newest_jobs(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure the newest ten jobs come newest first, with no runner."""
    ids = run_jobs(provider, 12)

    response = client.get("/api/v1/sources/runners")

    jobs = response.json()[0]["jobs"]
    assert [job["id"] for job in jobs] == ids[::-1][:10]
    assert {(job["state"], job["runner"]) for job in jobs} == {("done", "none")}
