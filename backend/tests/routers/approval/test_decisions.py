"""
Tests for accept/reject decisions and the caller's ``can_decide``.

Candidates are pushed through the real intake route, then decided
through ``POST /api/v1/spaces/{space}/records/{id}/decisions``
(criteria 3, 16, 22).
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.approval.support import (
    approval_of,
    as_user,
    candidate,
    decide,
    push,
)
from tests.routers.conftest import record_path, seed


def _pushed(client: TestClient, **overrides: Any) -> dict[str, str]:
    """
    Push a fresh candidate.

    :param client: Test client.
    :param overrides: Candidate body overrides.
    :returns: The intake response body.
    """
    adr_uuid = uuid.uuid4()
    response = push(client, candidate(adr_uuid, **overrides))
    assert response.status_code == 201, response.text
    return response.json()


def test_reviewer_role_accepts(client: TestClient) -> None:
    """Ensure a reviewer role accepts the exact current digest."""
    pushed = _pushed(client)
    as_user(client)
    assert approval_of(client, pushed["adr_uuid"])["can_decide"] is True

    response = decide(
        client,
        pushed["adr_uuid"],
        comment="  Looks right.  ",
        expected_digest=pushed["digest"],
    )

    assert response.status_code == 201
    event = response.json()
    assert event["digest"] == pushed["digest"]
    assert event["action"] == "accepted"
    assert event["actor_id"] == client.get("/api/v1/me").json()["id"]
    assert event["comment"] == "Looks right."
    assert "record_id" not in event["provenance"]
    assert event["provenance"]["kind"] == "candidate"
    assert event["provenance"]["ref"] == "feature/catalog"
    approval = approval_of(client, pushed["adr_uuid"])
    assert approval["state"] == "accepted"
    assert approval["needs_approval"] is False
    assert approval["can_decide"] is False
    assert approval["decide_blocked_code"] == "already_decided"
    history = approval["history"]
    assert isinstance(history, list) and len(history) == 1
    assert history[0]["current_digest"] is True


def test_reader_is_not_eligible(client: TestClient) -> None:
    """Ensure read permission alone never allows a decision."""
    pushed = _pushed(client)
    as_user(client, sub="rob", roles=("adr-reader",))

    response = decide(client, pushed["adr_uuid"])
    approval = approval_of(client, pushed["adr_uuid"])

    assert response.status_code == 403
    assert response.json()["code"] == "not_eligible"
    assert "review" in response.json()["hint"]
    assert approval["can_decide"] is False
    assert approval["decide_blocked_code"] == "not_eligible"


def test_self_approval_is_refused(client: TestClient) -> None:
    """Ensure the author (by verified email) cannot decide (403)."""
    pushed = _pushed(client, author="Rita@Example.com")
    as_user(client, email="rita@example.com")

    response = decide(client, pushed["adr_uuid"])

    assert response.status_code == 403
    assert response.json()["code"] == "self_approval"
    blocked = approval_of(client, pushed["adr_uuid"])["decide_blocked_code"]
    assert blocked == "self_approval"


def test_deciding_twice_is_409(client: TestClient) -> None:
    """Ensure one formal decision per (identity, digest)."""
    pushed = _pushed(client)
    as_user(client)
    assert decide(client, pushed["adr_uuid"]).status_code == 201
    as_user(client, sub="carol")

    response = decide(client, pushed["adr_uuid"], "rejected")

    assert response.status_code == 409
    assert response.json()["code"] == "already_decided"


def test_expected_digest_mismatch_is_409(client: TestClient) -> None:
    """Ensure a reviewer never decides content they did not see."""
    pushed = _pushed(client)
    as_user(client)

    response = decide(
        client, pushed["adr_uuid"], expected_digest="sha256-v1:" + "0" * 64
    )

    assert response.status_code == 409
    assert response.json()["code"] == "digest_changed"


def test_rejection_needs_approval(client: TestClient) -> None:
    """Ensure a rejected record appears in the needs-approval filter."""
    pushed = _pushed(client)
    as_user(client)

    assert decide(client, pushed["adr_uuid"], "rejected").status_code == 201
    listed = client.get("/api/v1/records", params={"needs_approval": "true"})

    ids = {item["adr_uuid"]: item for item in listed.json()["items"]}
    assert ids[pushed["adr_uuid"]]["approval_state"] == "rejected"


def test_unknown_record_is_404(client: TestClient) -> None:
    """Ensure deciding an unknown record answers 404."""
    as_user(client)

    response = decide(client, str(uuid.uuid4()))

    assert response.status_code == 404
    assert response.json()["code"] == "record_not_found"


def test_comment_and_extra_fields_are_validated(
    client: TestClient,
) -> None:
    """Ensure unusable comments and unknown fields answer 422."""
    pushed = _pushed(client)
    as_user(client)

    long_comment = decide(client, pushed["adr_uuid"], comment="x" * 2001)
    nul = decide(client, pushed["adr_uuid"], comment="a\0b")
    extra = decide(client, pushed["adr_uuid"], digest="sha256-v1:00")

    assert long_comment.status_code == 422
    assert nul.status_code == 422
    assert extra.status_code == 422


def test_decisions_need_authentication(client: TestClient) -> None:
    """Ensure a push token cannot record decisions."""
    pushed = _pushed(client)
    client.cookies.clear()

    response = client.post(
        f"{record_path(pushed['adr_uuid'])}/decisions",
        json={"action": "accepted"},
        headers={"Authorization": "Bearer not-a-jwt"},
    )

    assert response.status_code == 401


def test_history_is_append_only(
    client: TestClient,
    clean_engine: Engine,
) -> None:
    """Ensure stored decisions are immutable."""
    pushed = _pushed(client)
    as_user(client)
    event = decide(client, pushed["adr_uuid"]).json()

    history = approval_of(client, pushed["adr_uuid"])["history"]

    assert isinstance(history, list)
    assert [h["id"] for h in history] == [event["id"]]
    for statement in (
        "UPDATE decision_event SET comment = 'tampered'",
        "DELETE FROM decision_event",
    ):
        with pytest.raises(DBAPIError):
            with clean_engine.begin() as connection:
                connection.execute(text(statement))


def test_unapprovable_records_cannot_be_decided(
    client: TestClient,
    provider: PostgresStoreProvider,
) -> None:
    """Ensure content that is not valid UTF-8 answers 409."""
    content = f"---\nuuid: {uuid.uuid4()}\ntitle: x\n---\nCaf\xe9\n"
    with provider.unit_of_work() as store:
        record_id = seed(store, content=content.encode("latin-1"))
    as_user(client)

    response = decide(client, str(record_id))

    assert response.status_code == 409
    assert response.json()["code"] == "not_approvable"
    approval = approval_of(client, str(record_id))
    assert approval["approvable"] is False
    assert approval["decide_blocked_code"] == "not_approvable"
