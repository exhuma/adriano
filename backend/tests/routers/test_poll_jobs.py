"""
Tests for "Poll now" as a job: ``POST`` and ``GET .../sources/jobs``.

The module's catalog has namespace ``test`` (``central`` pollable,
``inbox`` push-only; ``reader-a`` reads, ``operator-a`` operates),
``second`` (``remote``; ``reader-b`` reads) and ``quiet``, whose only
registration is push-only. ``admin`` reads and operates everything. The
web only enqueues: no test here polls.
"""

import datetime
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, text

from app.config import Settings, get_settings
from app.main import create_app
from app.storage.port import (
    JobError,
    JobOutcome,
    PollJobRequest,
    PollStatus,
    PollTrigger,
    RunnerStart,
)
from app.storage.postgres.poll_jobs import POLL_JOB_CHANNEL
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import https_client, sign_in
from tests.storage.conftest import database_url_for_tests

#: Upper bound for waiting on a notification; never a fixed sleep.
DEADLINE_SECONDS = 30

CATALOG = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [r]}}]
namespaces:
  - id: test
    title: Test
    approval_policy: global
    access: {read: [reader-a], operate: [operator-a]}
  - id: second
    title: Second
    approval_policy: global
    access: {read: [reader-b]}
  - id: quiet
    title: Quiet
    approval_policy: global
sources:
  - {id: central, namespace: test, type: filesystem, root: ./r,
     published_ref: local}
  - {id: inbox, namespace: test, type: filesystem, root: ./r,
     published_ref: local, intake: [push]}
  - {id: remote, namespace: second, type: filesystem, root: ./r,
     published_ref: local}
  - {id: letters, namespace: quiet, type: filesystem, root: ./r,
     published_ref: local, intake: [push]}
access: {read: [admin], operate: [admin]}
"""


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


def post_job(
    client: TestClient, namespace: str = "test", source_id: str | None = None
) -> Response:
    """
    Request a poll job.

    :param client: Test client.
    :param namespace: Namespace of the URL.
    :param source_id: Registration of the body, ``None`` to omit it.
    :returns: The response.
    """
    body = {} if source_id is None else {"source_id": source_id}
    return client.post(f"/api/v1/ns/{namespace}/sources/jobs", json=body)


def refusal(response: Response) -> tuple[int, str]:
    """
    Summarise an error response.

    :param response: The response.
    :returns: Status and error code.
    """
    return response.status_code, response.json()["code"]


def test_request_answers_202_with_the_job_and_its_location(
    client: TestClient,
) -> None:
    """Ensure a request answers 202, the pending job and its address."""
    response = post_job(client)

    assert response.status_code == 202
    job = response.json()
    assert response.headers["location"] == (
        f"/api/v1/ns/test/sources/jobs/{job['id']}"
    )
    assert {
        key: job[key]
        for key in (
            "namespace",
            "source_id",
            "trigger",
            "state",
            "requested_by_display",
            "outcome",
            "error",
            "runner",
        )
    } == {
        "namespace": "test",
        "source_id": None,
        "trigger": "api",
        "state": "pending",
        "requested_by_display": "Test User",
        "outcome": [],
        "error": None,
        "runner": "none",
    }
    assert client.get(response.headers["location"]).json() == job


def test_request_stores_only_the_display_name(
    client: TestClient, clean_engine: Engine
) -> None:
    """Ensure the job keeps the requester's display name and nothing else."""
    post_job(client, source_id="central")

    with clean_engine.connect() as connection:
        stored = connection.execute(
            text("SELECT requested_by FROM poll_job")
        ).scalar_one()

    assert stored == {"display": "Test User"}


def test_a_pending_job_is_reused(client: TestClient) -> None:
    """Ensure the same request while one is pending returns that job."""
    first = post_job(client, source_id="central")

    second = post_job(client, source_id="central")

    assert second.status_code == 202
    assert second.json()["id"] == first.json()["id"]
    assert second.headers["location"] == first.headers["location"]


def test_a_pending_namespace_job_absorbs_a_source_request(
    client: TestClient,
) -> None:
    """Ensure a request for one source gets the pending namespace job."""
    whole = post_job(client)

    one = post_job(client, source_id="central")

    assert one.status_code == 202
    assert (one.json()["id"], one.json()["source_id"]) == (
        whole.json()["id"],
        None,
    )


def test_hidden_namespace_answers_like_an_unknown_one(
    client: TestClient,
) -> None:
    """Ensure a namespace without a grant is refused like a missing one."""
    sign_in(client, sub="reader", roles=["reader-a"])

    hidden = post_job(client, "second")
    unknown = post_job(client, "nowhere")

    assert refusal(hidden) == (404, "namespace_not_found")
    assert hidden.text == unknown.text


def test_reader_cannot_request_a_poll(client: TestClient) -> None:
    """Ensure read on a namespace allows no poll request."""
    sign_in(client, sub="reader", roles=["reader-a"])

    response = post_job(client, source_id="central")

    assert refusal(response) == (403, "permission_required")
    assert "'operate'" in response.json()["detail"]


def test_operator_requests_a_poll_of_an_operated_namespace(
    client: TestClient,
) -> None:
    """Ensure operate without read is enough to request a poll."""
    sign_in(client, sub="operator", roles=["operator-a"])

    response = post_job(client, source_id="central")

    assert response.status_code == 202


def test_source_of_another_namespace_answers_like_an_unknown_one(
    client: TestClient,
) -> None:
    """Ensure a registration of another namespace is not found here."""
    elsewhere = post_job(client, source_id="remote")
    unknown = post_job(client, source_id="nope")

    assert refusal(elsewhere) == (404, "source_not_found")
    assert elsewhere.text == unknown.text.replace("nope", "remote")


@pytest.mark.parametrize(
    ("namespace", "source_id"), [("test", "inbox"), ("quiet", None)]
)
def test_nothing_pollable_is_409(
    client: TestClient, namespace: str, source_id: str | None
) -> None:
    """Ensure a push-only source or namespace cannot be polled."""
    response = post_job(client, namespace, source_id)

    assert refusal(response) == (409, "not_pollable")


def test_unloaded_catalog_is_503(
    test_settings: Settings, clean_engine: Engine
) -> None:
    """Ensure no request is checked without a catalog file."""
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    with https_client(app) as unloaded:
        sign_in(unloaded, roles=["admin"])
        response = post_job(unloaded)

    assert refusal(response) == (503, "config_unavailable")


@pytest.fixture
def listener() -> Iterator[psycopg.Connection]:
    """
    Listen on the poll-job channel on a connection of its own.

    :returns: The autocommit connection.
    """
    with psycopg.connect(database_url_for_tests(), autocommit=True) as conn:
        conn.execute(f"LISTEN {POLL_JOB_CHANNEL}")
        yield conn


@pytest.mark.parametrize("repeat", [1, 2], ids=["new", "reused"])
def test_every_request_wakes_the_runner(
    client: TestClient, listener: psycopg.Connection, repeat: int
) -> None:
    """Ensure each request notifies the namespace, a reused job too."""
    for _ in range(repeat):
        post_job(client)

    delivered = list(
        listener.notifies(timeout=DEADLINE_SECONDS, stop_after=repeat)
    )

    assert [(n.channel, n.payload) for n in delivered] == [
        (POLL_JOB_CHANNEL, "test")
    ] * repeat


def seed_job(provider: PostgresStoreProvider, namespace: str) -> uuid.UUID:
    """
    Enqueue a whole-namespace job directly.

    :param provider: Store provider.
    :param namespace: Its namespace.
    :returns: The job id.
    """
    request = PollJobRequest(
        namespace=namespace, source_id=None, trigger=PollTrigger.SCHEDULE
    )
    with provider.unit_of_work() as store:
        return store.enqueue_poll_job(request).id


def test_hidden_job_answers_like_an_unknown_one(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure a job of a hidden namespace is not found, byte for byte."""
    hidden = seed_job(provider, "second")
    sign_in(client, sub="reader", roles=["reader-a"])

    answers = {
        client.get(f"/api/v1/ns/{namespace}/sources/jobs/{job_id}").text
        for namespace, job_id in (
            ("second", hidden),
            ("second", uuid.uuid4()),
            ("nowhere", uuid.uuid4()),
            ("test", hidden),
        )
    }

    assert len(answers) == 1
    assert '"code":"job_not_found"' in answers.pop()


def test_job_of_another_namespace_is_not_found(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure a job is found only under its own namespace."""
    job_id = seed_job(provider, "second")

    other = client.get(f"/api/v1/ns/test/sources/jobs/{job_id}")
    unknown = client.get(f"/api/v1/ns/test/sources/jobs/{uuid.uuid4()}")
    own = client.get(f"/api/v1/ns/second/sources/jobs/{job_id}")

    assert refusal(other) == (404, "job_not_found")
    assert other.text == unknown.text
    assert own.status_code == 200


@pytest.mark.parametrize(("stopped", "runner"), [(False, "ok"), (True, "none")])
def test_job_tells_whether_a_runner_will_run_it(
    client: TestClient,
    provider: PostgresStoreProvider,
    stopped: bool,
    runner: str,
) -> None:
    """Ensure a job reads ``ok`` with a live runner, ``none`` once stopped."""
    with provider.unit_of_work() as store:
        store.upsert_runner(
            RunnerStart(
                namespace="test",
                instance_id="host:1:abc",
                version="dev",
                poll_interval_minutes=15,
            )
        )
        if stopped:
            store.stop_runner("test", "host:1:abc")
    location = post_job(client).headers["location"]

    response = client.get(location)

    assert response.json()["runner"] == runner
    assert "host:1:abc" not in response.text


def test_finished_job_shows_outcome_and_error(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure a finished job carries its outcome and error."""
    job_id = seed_job(provider, "test")
    with provider.unit_of_work() as store:
        store.claim_poll_job(job_id, "host:1:abc")
        store.finish_poll_job(
            job_id,
            [JobOutcome("central", PollStatus.OK, None)],
            JobError("internal_error", "unexpected error"),
        )

    job = client.get(f"/api/v1/ns/test/sources/jobs/{job_id}").json()

    assert (job["state"], job["outcome"], job["error"]) == (
        "failed",
        [{"source_id": "central", "status": "ok", "run_id": None}],
        {"code": "internal_error", "message": "unexpected error"},
    )
    assert datetime.datetime.fromisoformat(job["finished_at"])
