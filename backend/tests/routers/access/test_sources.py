"""
What readers and managers of A learn about the sources.

Both see A's sources and how many files are not indexed; only managers
see the problems of a sync and may start one. B and its source answer
both like unknown ones. Data and roles:
:mod:`tests.routers.access.support`.
"""

import pytest
from fastapi.testclient import TestClient

from tests.routers.access.support import (
    A_ERROR,
    A_SOURCES,
    A,
    B,
    leaks,
    sources,
)
from tests.routers.approval.support import as_user
from tests.support.catalog import source_id


def test_only_managers_see_the_problems(seeded: TestClient) -> None:
    """Ensure a reader learns that a sync failed, and a manager why."""
    read = sources(seeded)
    as_user(seeded, sub="manager-a", roles=("manager-a",))
    managed = sources(seeded)

    assert sorted(read) == sorted(managed) == A_SOURCES
    assert read["central"]["last_status"] == "failed"
    assert [source["problems"] for source in read.values()] == [None, None]
    [problem] = managed["central"]["problems"]
    assert problem["message"] == A_ERROR


@pytest.mark.parametrize("role", ["manager-a", "reader-a"])
def test_sources_count_not_indexed_entries_of_a_only(
    seeded: TestClient, role: str
) -> None:
    """Ensure the counts are those of A, and nothing of B shows."""
    as_user(seeded, sub=role, roles=(role,))

    response = seeded.get("/api/v1/sources")

    counts = {s["name"]: s["not_indexed_count"] for s in response.json()}
    assert counts == {"central": 1, "other": 0}
    assert leaks(response) == []


def test_only_managers_start_a_sync(seeded: TestClient) -> None:
    """Ensure a sync needs ``manage``, in the space of the source."""

    def sync(space: str, source: str) -> tuple[int, str]:
        path = f"/api/v1/spaces/{space}/sources/{source_id(source)}/sync"
        response = seeded.post(path)
        return response.status_code, response.text

    assert sync(A, "central")[0] == 403
    assert sources(seeded)["central"]["activity"] == "idle"
    as_user(seeded, sub="manager-a", roles=("manager-a",))
    assert sync(A, "central")[0] == 204
    assert sources(seeded)["central"]["activity"] == "queued"
    assert sync(A, "remote")[0] == 404
    status, text = sync(B, "remote")
    assert (status, text.replace(B, "nowhere")) == sync("nowhere", "remote")
