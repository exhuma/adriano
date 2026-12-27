"""
Each space is decided under its own approval policy, end to end.

The catalog of :func:`tests.routers.approval.support.catalog_yaml`
(space ``test`` under policy ``global``) gets a second space
``second`` with the pushable registration ``remote``. The policy of
``second`` is chosen per test through the indirectly parametrized
``catalog_file`` fixture (:data:`SECOND`): its own board with other
reviewers that allows self-approval (the default), a policy that
requires no approval, or none at all. The same UUID is pushed into both
spaces, so the two ADRs differ only by their space.
"""

import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from tests.routers.approval.support import (
    POLICY,
    CatalogExtra,
    as_user,
    candidate,
    catalog_yaml,
    push,
)
from tests.routers.approval.test_spaces import REMOTE_TOKEN
from tests.routers.conftest import record_path

ADR = uuid.UUID("0b0c2f4e-4444-4a4a-9a9a-000000000001")

#: Policy choices for space ``second``: the entry appended to
#: ``approval_policies`` and the id ``second`` names (``None``: no
#: ``approval_policy`` at all).
SECOND: dict[str, tuple[str, str | None]] = {
    "board": (
        "  - id: second-board\n"
        "    version: 7\n"
        "    reviewers:\n"
        "      roles: [second-reviewer]\n"
        "    allow_self_approval: true\n",
        "second-board",
    ),
    "open": ("  - id: open\n    version: 1\n    required: false\n", "open"),
    "missing": ("", None),
}


@pytest.fixture
def catalog_file(
    tmp_path: Path,
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Path:
    """
    Write the catalog with space ``second`` under a chosen policy.

    :param tmp_path: Pytest temporary directory.
    :param root: Filesystem root.
    :param monkeypatch: Pytest monkeypatch (exports the push token).
    :param request: Carries the :data:`SECOND` key (default ``board``).
    :returns: The file path.
    """
    monkeypatch.setenv("ADRIANO_PUSH_TOKEN_REMOTE", REMOTE_TOKEN)
    entry, reference = SECOND[getattr(request, "param", "board")]
    text = catalog_yaml(
        root, POLICY + entry, extra=CatalogExtra(second=reference or "")
    )
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _push_both(client: TestClient, **overrides: Any) -> None:
    """
    Push :data:`ADR` into ``test`` and into ``second``.

    :param client: Test client.
    :param overrides: Candidate body overrides for both pushes.
    """
    here = push(client, candidate(ADR, **overrides))
    there = push(
        client,
        candidate(ADR, source_id="remote", **overrides),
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


def test_decision_records_the_policy_of_its_space(
    client: TestClient,
) -> None:
    """Ensure the event carries the space's policy id and version."""
    _push_both(client)
    as_user(client, sub="sam", roles=("adr-reader", "second-reviewer"))

    response = _decide(client, "second")

    assert response.status_code == 201, response.text
    event = response.json()
    assert (event["policy_id"], event["policy_version"]) == ("second-board", 7)
    assert _approval(client, "second")["state"] == "accepted"
    assert _approval(client, "test")["state"] == "pending"


def test_detail_summarises_the_policy_of_its_space(
    client: TestClient,
) -> None:
    """Ensure each ADR's approval block shows its space's policy."""
    _push_both(client)

    here = _approval(client, "test")["policy"]
    there = _approval(client, "second")["policy"]

    assert (here["id"], here["version"]) == ("global", 3)
    assert there == {
        "status": "configured",
        "id": "second-board",
        "version": 7,
        "required": True,
        "allow_self_approval": True,
    }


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


@pytest.mark.parametrize("catalog_file", ["open"], indirect=True)
def test_space_without_required_approval_refuses_decisions(
    client: TestClient,
) -> None:
    """Ensure ``required: false`` applies to its space only."""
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


@pytest.mark.parametrize("catalog_file", ["missing"], indirect=True)
def test_space_without_a_policy_refuses_decisions(
    client: TestClient,
) -> None:
    """Ensure a missing policy blocks its space only."""
    _push_both(client)
    as_user(client)

    there = _decide(client, "second")
    here = _decide(client, "test")

    assert there.status_code == 409
    assert there.json()["code"] == "policy_missing"
    approval = _approval(client, "second")
    assert approval["state"] == "policy_missing"
    assert approval["policy"]["status"] == "missing"
    assert here.status_code == 201, here.text


def _reviewer(client: TestClient) -> dict[str, bool]:
    """
    Read the caller's eligibility per space from ``/api/v1/me``.

    :param client: Test client.
    :returns: Space id to ``eligible``.
    """
    body = client.get("/api/v1/me").json()
    return {ns["id"]: ns["reviewer"]["eligible"] for ns in body["spaces"]}


def test_me_reports_eligibility_per_space(client: TestClient) -> None:
    """Ensure /me lists every space with its own eligibility."""
    as_user(client)
    rita = _reviewer(client)
    as_user(client, sub="sam", roles=("adr-reader", "second-reviewer"))
    sam = _reviewer(client)

    assert list(rita) == ["test", "second"]
    assert rita == {"test": True, "second": False}
    assert sam == {"test": False, "second": True}


@pytest.mark.parametrize("catalog_file", ["missing"], indirect=True)
def test_me_explains_a_missing_policy(client: TestClient) -> None:
    """Ensure nobody is eligible where the policy is missing, with why."""
    as_user(client)

    body = client.get("/api/v1/me").json()

    second = next(ns for ns in body["spaces"] if ns["id"] == "second")
    assert second["title"] == "Second"
    assert second["reviewer"]["eligible"] is False
    assert "missing" in second["reviewer"]["reason"]
