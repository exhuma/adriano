"""
Each space is decided under its own settings, end to end.

The space ``test`` keeps the defaults; ``second`` lets authors approve
their own work and has a reviewer role of its own. The same UUID is
pushed into both spaces, so the two ADRs differ only by their space.
"""

import dataclasses
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine

from tests.routers.approval.support import (
    SECOND_SPACE,
    TEST_SPACE,
    as_user,
    candidate,
    push,
    token_of,
)
from tests.routers.conftest import record_path
from tests.support.catalog import SpaceSpec, set_policy

ADR = uuid.UUID("0b0c2f4e-4444-4a4a-9a9a-000000000001")

REMOTE_TOKEN = token_of("remote")


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name the spaces ``test`` and ``second``.

    :returns: The spaces.
    """
    roles = {"adr-reader": ("read",), "adr-reviewer": ("read",)}
    second = dataclasses.replace(
        SECOND_SPACE,
        roles={**roles, "second-reviewer": ("review",)},
        allow_self_approval=True,
    )
    return (TEST_SPACE, second)


def _push_both(client: TestClient, **overrides: Any) -> None:
    """
    Push :data:`ADR` into ``test`` and into ``second``.

    :param client: Test client.
    :param overrides: Candidate body overrides for both pushes.
    """
    here = push(client, candidate(ADR, **overrides))
    there = push(
        client,
        candidate(ADR, **overrides),
        token=REMOTE_TOKEN,
    )
    assert (here.status_code, there.status_code) == (201, 201), there.text


def _decide(client: TestClient, space: str) -> Response:
    """
    Accept :data:`ADR` in a space with the current identity.

    :param client: Test client.
    :param space: Space.
    :returns: The response.
    """
    return client.post(
        f"{record_path(ADR, space=space)}/decisions",
        json={"action": "accepted"},
    )


def _approval(client: TestClient, space: str) -> Any:
    """
    Read the approval block of :data:`ADR` in a space.

    :param client: Test client.
    :param space: Space.
    :returns: The approval block.
    """
    response = client.get(record_path(ADR, space=space))
    assert response.status_code == 200, response.text
    return response.json()["approval"]


def test_reviewer_of_one_space_cannot_decide_in_another(
    client: TestClient,
) -> None:
    """Ensure eligibility comes from the policy of the ADR's space."""
    _push_both(client)
    as_user(client)

    here = _decide(client, "test")
    there = _decide(client, "second")

    assert here.status_code == 201, here.text
    assert there.status_code == 403
    assert there.json()["code"] == "not_eligible"
    assert _approval(client, "second")["decide_blocked_code"] == "not_eligible"


def test_detail_summarises_the_policy_of_its_space(
    client: TestClient,
) -> None:
    """Ensure each ADR's approval block shows its space's policy."""
    _push_both(client)
    as_user(client)

    here = _approval(client, "test")["policy"]
    there = _approval(client, "second")["policy"]

    assert here == {"required": True, "allow_self_approval": False}
    assert there == {"required": True, "allow_self_approval": True}


def test_self_approval_follows_the_policy_of_the_space(
    client: TestClient,
) -> None:
    """Ensure only the space whose policy forbids it refuses."""
    _push_both(client, author="Sam@Example.com")
    as_user(
        client,
        sub="sam",
        roles=("adr-reviewer", "second-reviewer"),
        email="sam@example.com",
    )

    here = _decide(client, "test")
    there = _decide(client, "second")

    assert here.status_code == 403
    assert here.json()["code"] == "self_approval"
    assert there.status_code == 201, there.text


def test_space_without_required_approval_refuses_decisions(
    client: TestClient, clean_engine: Engine
) -> None:
    """Ensure a space without required approval refuses verdicts, alone."""
    set_policy(clean_engine, "second", approval_required=False)
    _push_both(client)
    as_user(client)
    needing = client.get("/api/v1/records", params={"needs_approval": "true"})

    there = _decide(client, "second")
    here = _decide(client, "test")

    assert [i["space"] for i in needing.json()["items"]] == ["test"]
    assert _approval(client, "second")["state"] == "not_required"
    assert there.status_code == 409
    assert there.json()["code"] == "approval_not_required"
    assert here.status_code == 201, here.text


def _reviewer(client: TestClient) -> dict[str, bool]:
    """
    Read the caller's eligibility per space from ``/api/v1/me``.

    :param client: Test client.
    :returns: Space id to ``eligible``.
    """
    body = client.get("/api/v1/me").json()
    return {ns["slug"]: ns["reviewer"]["eligible"] for ns in body["spaces"]}


def test_me_reports_eligibility_per_space(client: TestClient) -> None:
    """Ensure /me lists every space with its own eligibility."""
    as_user(client)
    rita = _reviewer(client)
    as_user(client, sub="sam", roles=("adr-reader", "second-reviewer"))
    sam = _reviewer(client)

    assert list(rita) == ["second", "test"]
    assert rita == {"test": True, "second": False}
    assert sam == {"test": False, "second": True}
