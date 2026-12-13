"""
What ``read`` and ``operate`` on A reveal of the sources, and polls.

An operator of A sees A's registrations with their errors and Not
indexed counts but none of A's records, entries or decisions; a reader
of A sees A's registrations and counts without error details and
cannot poll. B's registration answers both like an unknown id. Data
and roles: :mod:`tests.routers.access.support`.
"""

import pytest
from fastapi.testclient import TestClient

from app.storage.port import PollStatus
from tests.routers.access.support import (
    A_ENTRY,
    A_ERROR,
    A_PUB,
    A_SOURCES,
    UNKNOWN,
    A,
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


def test_operator_polls_only_operated_sources(seeded: TestClient) -> None:
    """Ensure a poll of everything covers the operated namespaces only."""
    as_user(seeded, sub="operator", roles=("operator-a",))

    every = seeded.post("/api/v1/sources/poll")
    hidden = seeded.post("/api/v1/sources/remote/poll")
    unknown = seeded.post("/api/v1/sources/nope/poll")

    assert every.status_code == 202
    assert every.json()["accepted"] == ["central", "pollonly"]
    assert hidden.status_code == 404
    assert hidden.text == unknown.text.replace("nope", "remote")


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
    """Ensure read on A allows no poll; B's sources stay unknown."""
    every = seeded.post("/api/v1/sources/poll")
    own = seeded.post("/api/v1/sources/central/poll")
    hidden = seeded.post("/api/v1/sources/remote/poll")
    unknown = seeded.post("/api/v1/sources/nope/poll")

    assert (every.status_code, own.status_code) == (403, 403)
    assert own.json()["code"] == "permission_required"
    assert hidden.status_code == 404
    assert hidden.text == unknown.text.replace("nope", "remote")
