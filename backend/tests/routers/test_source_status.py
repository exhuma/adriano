"""Tests of how a source is doing: the sources list and ``/healthz``."""

import datetime

import pytest
from fastapi.testclient import TestClient
from purveyor.sources.models import Source
from purveyor.sync.models import Job, JobState
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from tests.auth_helpers import sign_in
from tests.support.catalog import source_id as id_of
from tests.support.runner import fail_sync, sync_files

CENTRAL = f"/api/v1/spaces/test/sources/{id_of('central')}"


def _central(client: TestClient) -> dict[str, object]:
    """
    Read the status of the source ``central``.

    :param client: Test client.
    :returns: The status.
    """
    sources = client.get("/api/v1/sources").json()
    return next(s for s in sources if s["name"] == "central")


def _reader(client: TestClient) -> dict[str, object]:
    """
    Read the status of the source ``central`` as a reader.

    :param client: Test client, signed in as a reader afterwards.
    :returns: The status.
    """
    sign_in(client, roles=["adr-reader"])
    return _central(client)


def test_a_source_that_works_is_fresh(client: TestClient) -> None:
    """Ensure a good sync shows as success; problems are for managers."""
    never = _central(client)
    sync_files(client, {"platform": {"adr/2024-01-01-a.md": "no ADR"}})
    synced = _central(client)
    reader = _reader(client)

    assert (never["last_status"], never["stale"]) == ("never", True)
    assert (synced["last_status"], synced["stale"]) == ("partial", False)
    assert synced["not_indexed_count"] == 1
    [problem] = synced["problems"]
    assert problem["code"] == "missing_frontmatter"
    assert problem["subject"] == "platform/adr/2024-01-01-a.md"
    assert reader == synced | {"problems": None}


def test_a_failed_sync_keeps_the_time_of_the_last_success(
    client: TestClient,
) -> None:
    """Ensure a failure makes a source stale and says why to managers."""
    sync_files(client, {"platform": {}})
    good = _central(client)
    fail_sync("central", "git.example does not answer")
    failed = _central(client)

    assert good["last_status"] == "ok"
    assert (failed["last_status"], failed["stale"]) == ("failed", True)
    assert failed["last_success_at"] == good["last_success_at"]
    assert failed["problems"] == [
        {
            "code": "unreachable",
            "subject": "",
            "message": "git.example does not answer",
        }
    ]


@pytest.mark.parametrize(
    ("minutes", "waiting"), [(1, False), (20, True)], ids=["short", "long"]
)
def test_a_sync_nobody_takes_waits_for_a_runner(
    client: TestClient, clean_engine: Engine, minutes: int, waiting: bool
) -> None:
    """Ensure "Sync now" without a runner is visible after some minutes."""
    now = datetime.datetime.now(datetime.UTC)
    later = now + datetime.timedelta(days=1)
    with Session(clean_engine) as session, session.begin():
        session.execute(update(Source).values(next_sync_at=later))
    asked = client.post(f"{CENTRAL}/sync")
    with Session(clean_engine) as session, session.begin():
        session.execute(
            update(Job)
            .where(Job.state == JobState.QUEUED)
            .values(created_at=now - datetime.timedelta(minutes=minutes))
        )

    source = _central(client)
    health = client.get("/healthz")

    assert asked.status_code == 204
    assert source["activity"] == "queued"
    assert source["waiting_for_runner"] is waiting
    assert health.status_code == 200
    assert health.json()["runners"] == ("waiting" if waiting else "ok")
