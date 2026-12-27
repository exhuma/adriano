"""
The governance loop end to end: push -> accept -> publish -> edit.

A candidate is pushed and accepted; the identical file (with CRLF line
endings and a BOM) is then delivered by a sync; later the file is edited
and synced again.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.routers.approval.support import (
    adr_text,
    approval_of,
    as_user,
    candidate,
    decide,
    push,
    sync_as_manager,
)
from tests.routers.conftest import get_detail, record_path
from tests.support.catalog import set_policy

ADR = uuid.UUID("5d2a7c61-0c4e-4f43-9a61-3c1d1f1e0a01")
#: Ref of the pushed candidates (the :func:`candidate` default).
REF = "feature/catalog"
FILE = "doc/decisions/2024-03-01-use-a-catalog.md"


def _sync(client: TestClient, text: str) -> None:
    """Publish the ADR with CRLF and a BOM, as Windows editors do."""
    content = b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode()
    sync_as_manager(client, {"platform": {FILE: content}})
    [source, _other] = client.get("/api/v1/sources").json()
    assert source["last_status"] == "ok"


def _published_id(client: TestClient) -> str:
    """Find the single published record."""
    items = client.get("/api/v1/records", params={"state": "published"}).json()[
        "items"
    ]
    assert len(items) == 1
    return items[0]["adr_uuid"]


@pytest.fixture
def accepted(client: TestClient) -> dict[str, str]:
    """
    Push a candidate and accept it as a reviewer.

    :param client: Test client.
    :returns: The intake response body.
    """
    pushed = push(client, candidate(ADR, path=FILE)).json()
    as_user(client)
    assert decide(client, pushed["adr_uuid"]).status_code == 201
    return pushed


def test_identical_content_is_accepted_when_published(
    client: TestClient,
    accepted: dict[str, str],
) -> None:
    """Ensure promotion keeps the digest and the acceptance history."""
    _sync(client, adr_text(ADR))
    published_id = _published_id(client)
    detail = get_detail(client, published_id)
    approval = approval_of(client, published_id)

    metadata = detail["metadata"]
    assert isinstance(metadata, dict)
    assert metadata["kind"] == "published"
    assert metadata["digest"] == accepted["digest"]
    assert approval["state"] == "accepted"
    history = approval["history"]
    assert isinstance(history, list) and len(history) == 1
    assert history[0]["current_digest"] is True
    assert history[0]["provenance"]["kind"] == "candidate"
    assert approval["divergence"] is None
    candidate_state = approval_of(client, accepted["adr_uuid"], REF)["state"]
    assert candidate_state == "accepted"
    diff = client.get(f"{record_path(published_id)}/diff").json()
    assert diff["base"] is None
    assert diff["reason"] == "no_prior_revision"


def test_edited_content_needs_new_approval_and_diffs(
    client: TestClient,
    accepted: dict[str, str],
) -> None:
    """Ensure an edit changes the digest and keeps the old history."""
    _sync(client, adr_text(ADR))
    published_id = _published_id(client)
    _sync(client, adr_text(ADR, body="We use a catalog and a review."))
    approval = approval_of(client, published_id)
    diff = client.get(f"{record_path(published_id)}/diff")

    assert approval["state"] == "changed_since_acceptance"
    assert approval["needs_approval"] is True
    assert approval["digest"] != accepted["digest"]
    assert approval["last_accepted_digest"] == accepted["digest"]
    history = approval["history"]
    assert isinstance(history, list) and len(history) == 1
    assert history[0]["current_digest"] is False
    divergence = approval["divergence"]
    assert isinstance(divergence, dict)
    assert divergence["kind"] == "published_not_accepted"
    assert divergence["other_rows"] == [
        {"space": "test", "adr_uuid": accepted["adr_uuid"], "ref": REF}
    ]
    candidate_view = approval_of(client, accepted["adr_uuid"], REF)
    assert candidate_view["state"] == "accepted"
    candidate_divergence = candidate_view["divergence"]
    assert isinstance(candidate_divergence, dict)
    assert candidate_divergence["kind"] == "published_differs"
    assert diff.status_code == 200
    body = diff.json()
    assert body["base"]["digest"] == accepted["digest"]
    assert body["base"]["label"] == "last accepted"
    assert body["base"]["decided_at"]
    assert body["target"]["label"] == "current revision"
    assert body["identical"] is False
    assert "-We use a catalog." in body["unified_diff"]
    assert "+We use a catalog and a review." in body["unified_diff"]
    assert (body["lines_added"], body["lines_removed"]) == (1, 1)
    assert accepted["digest"][len("sha256-v1:") :][:12] in body["unified_diff"]


def test_diff_refuses_unrelated_digests(
    client: TestClient, accepted: dict[str, str]
) -> None:
    """Ensure the diff endpoint is not an arbitrary snapshot reader."""
    other = push(client, candidate(uuid.uuid4(), ref="feature/b")).json()
    url = f"{record_path(accepted['adr_uuid'])}/diff"

    unrelated = client.get(url, params={"from": other["digest"]})
    unknown = client.get(url, params={"to": "sha256-v1:" + "0" * 64})

    assert unrelated.status_code == 404
    assert unrelated.json()["code"] == "unknown_revision"
    assert unknown.status_code == 404


def test_candidate_diff_uses_previous_revision(client: TestClient) -> None:
    """Ensure an undecided candidate diffs against its previous push."""
    first = push(client, candidate(ADR)).json()
    second = push(
        client, candidate(ADR, content=adr_text(ADR, body="Second."))
    ).json()

    diff = client.get(f"{record_path(first['adr_uuid'])}/diff").json()
    same = client.get(
        f"{record_path(first['adr_uuid'])}/diff",
        params={"from": second["digest"], "to": second["digest"]},
    ).json()

    assert diff["base"]["digest"] == first["digest"]
    assert diff["base"]["label"] == "previous revision"
    assert diff["target"]["digest"] == second["digest"]
    assert same["identical"] is True
    assert same["unified_diff"] == ""


def test_needs_approval_filter_across_states(
    client: TestClient,
    clean_engine: Engine,
    accepted: dict[str, str],
) -> None:
    """Ensure needs-approval covers every unmet state and no other."""
    _sync(client, adr_text(ADR, body="Different published text."))
    changed = _published_id(client)
    pending = push(client, candidate(uuid.uuid4(), ref="feature/p")).json()
    rejected = push(client, candidate(uuid.uuid4(), ref="feature/r")).json()
    as_user(client)
    assert decide(client, rejected["adr_uuid"], "rejected").status_code == 201

    def needing() -> set[tuple[str, str]]:
        response = client.get(
            "/api/v1/records", params={"needs_approval": "true"}
        )
        return {
            (item["adr_uuid"], item["ref"]) for item in response.json()["items"]
        }

    # One hit per ADR: the accepted ADR shows its (changed) published row.
    everything = {
        (changed, "local"),
        (pending["adr_uuid"], "feature/p"),
        (rejected["adr_uuid"], "feature/r"),
    }
    assert needing() == everything
    set_policy(clean_engine, "test", approval_required=False)
    assert needing() == set()
