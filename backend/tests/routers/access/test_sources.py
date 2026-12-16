"""
What ``read`` and ``operate`` on A reveal of the sources, and polls.

An operator of A sees A's registrations with their errors and Not
indexed counts but none of A's records, entries or decisions; a reader
of A sees A's registrations and counts without error details and
cannot poll. B and its registration answer both like unknown ones.
Data and roles: :mod:`tests.routers.access.support`.
"""

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.storage.port import PollStatus
from tests.routers.access.support import (
    A_ENTRY,
    A_ERROR,
    A_PUB,
    A_SOURCES,
    UNKNOWN,
    A,
    B,
    entry_path,
    leaks,
    sources,
    swapped,
)
from tests.routers.approval.support import as_user
from tests.routers.conftest import record_path


def test_operator_sees_sources_with_errors(seeded: TestClient) -> None:
    """Ensure operate on A shows A's sources and their errors only."""
    as_user(seeded, sub="operator", roles=("operator-a",))

    listed = sources(seeded)

    assert sorted(listed) == A_SOURCES
    assert listed["central"]["config_error"] == A_ERROR
    assert listed["central"]["config_error_code"] is not None
    assert listed["central"]["last_error"] == {"message": A_ERROR}


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/records",
        record_path(A_PUB),
        f"{record_path(A_PUB)}/diff",
        "/api/v1/facets",
        "/api/v1/not-indexed",
        entry_path(A_ENTRY),
    ],
)
def test_operator_cannot_read_records(seeded: TestClient, path: str) -> None:
    """Ensure operate on A does not reveal A's records."""
    as_user(seeded, sub="operator", roles=("operator-a",))

    response = seeded.get(path)

    assert response.status_code == 403
    assert str(A_PUB) not in response.text


@pytest.mark.parametrize("role", ["operator-a", "reader-a"])
def test_sources_count_not_indexed_entries_of_a_only(
    seeded: TestClient, role: str
) -> None:
    """Ensure read or operate on A shows A's Not indexed counts, not B's."""
    as_user(seeded, sub=role, roles=(role,))

    response = seeded.get("/api/v1/sources")

    assert response.status_code == 200
    counts = {s["id"]: s["not_indexed_count"] for s in response.json()}
    assert counts == {"central": 1, "other": 0, "pollonly": 0}
    assert leaks(response) == []


def test_operator_cannot_decide(seeded: TestClient) -> None:
    """Ensure operate on A, with read on B only, decides nothing in A."""
    as_user(seeded, sub="operator", roles=("operator-a", "reader-b"))
    body = {"action": "accepted"}

    operated = seeded.post(f"{record_path(A_PUB)}/decisions", json=body)
    unknown = seeded.post(f"{record_path(UNKNOWN)}/decisions", json=body)

    assert operated.status_code == 404
    assert operated.text == swapped(unknown, UNKNOWN, f"{A}:{A_PUB}")


def poll(client: TestClient, namespace: str, **body: str) -> Response:
    """
    Request a poll job.

    :param client: Test client.
    :param namespace: Namespace of the URL.
    :param body: The request body (``source_id``).
    :returns: The response.
    """
    return client.post(f"/api/v1/ns/{namespace}/sources/jobs", json=body)


def test_operator_polls_only_operated_sources(seeded: TestClient) -> None:
    """Ensure an operator of A polls A only; B answers like nothing."""
    as_user(seeded, sub="operator", roles=("operator-a",))

    every = poll(seeded, A)
    hidden = poll(seeded, B)
    unknown = poll(seeded, "nowhere")
    elsewhere = poll(seeded, A, source_id="remote")
    missing = poll(seeded, A, source_id="nope")

    assert every.status_code == 202
    assert every.json()["namespace"] == A
    assert hidden.status_code == 404
    assert hidden.text == unknown.text
    assert elsewhere.status_code == 404
    assert elsewhere.text == missing.text.replace("nope", "remote")


def test_reader_sees_sources_without_errors(seeded: TestClient) -> None:
    """Ensure read on A shows A's sources without error details."""
    listed = sources(seeded)

    assert sorted(listed) == A_SOURCES
    assert {
        (source["config_error"], source["config_error_code"])
        for source in listed.values()
    } == {(None, None)}
    assert [source["last_error"] for source in listed.values()] == [None] * 3
    assert listed["central"]["last_status"] == PollStatus.FAILED


def test_reader_cannot_poll(seeded: TestClient) -> None:
    """Ensure read on A allows no poll; B stays unknown."""
    every = poll(seeded, A)
    own = poll(seeded, A, source_id="central")
    hidden = poll(seeded, B)
    unknown = poll(seeded, "nowhere")

    assert (every.status_code, own.status_code) == (403, 403)
    assert own.json()["code"] == "permission_required"
    assert hidden.status_code == 404
    assert hidden.text == unknown.text
