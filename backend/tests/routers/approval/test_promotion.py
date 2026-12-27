"""
Promotion of an accepted candidate must not look like a duplicate.

Regression for the phase 07 smoke: a candidate pushed on a feature ref
is accepted, the identical file is then published (a sync),
and the published record's detail page reported ``duplicate_uuid``
against its own candidate. Rows of one UUID are revisions of one ADR;
only a second file claiming an indexed UUID is a duplicate, and it is
not indexed at all (it goes to the not-indexed list).
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.storage.port import IntakeKind
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.approval.support import (
    adr_text,
    as_user,
    candidate,
    decide,
    push,
    sync_as_manager,
)
from tests.routers.conftest import get_detail
from tests.storage.conftest import EVERYTHING

ADR = uuid.UUID("7f3b1e52-4c1d-4a8e-9b0f-2d6e8c4a1b01")
LINKER = uuid.UUID("7f3b1e52-4c1d-4a8e-9b0f-2d6e8c4a1b02")
FILE = "doc/decisions/2024-03-01-use-a-catalog.md"
REF = "feature/ui-demo"


def _published(client: TestClient) -> list[str]:
    """List the ids of every published record, by path."""
    response = client.get("/api/v1/records", params={"state": "published"})
    items = sorted(response.json()["items"], key=lambda item: item["path"])
    return [item["adr_uuid"] for item in items]


def _codes(detail: dict[str, Any]) -> list[str]:
    """List the issue codes of a detail payload."""
    return [issue["code"] for issue in detail["issues"]]


@pytest.fixture
def promoted(client: TestClient) -> dict[str, str]:
    """
    Push and accept a candidate, then publish identical content.

    :param client: Test client.
    :returns: ``{"candidate": id, "published": id, "digest": digest}``.
    """
    pushed = push(client, candidate(ADR, path=FILE, ref=REF)).json()
    as_user(client)
    assert decide(client, pushed["adr_uuid"]).status_code == 201
    sync_as_manager(client, {"platform": {FILE: adr_text(ADR)}})
    (published_id,) = _published(client)
    return {
        "candidate": pushed["adr_uuid"],
        "published": published_id,
        "digest": pushed["digest"],
    }


def test_promoted_record_has_no_duplicate_uuid(
    client: TestClient, promoted: dict[str, str]
) -> None:
    """Ensure the published row is not a duplicate of its own candidate."""
    published = get_detail(client, promoted["published"])
    candidate_detail = get_detail(client, promoted["candidate"], REF)

    assert "duplicate_uuid" not in _codes(published)
    assert "duplicate_uuid" not in _codes(candidate_detail)
    assert published["metadata"]["digest"] == promoted["digest"]
    approval = published["approval"]
    assert approval["state"] == "accepted"
    assert approval["approvable"] is True
    assert approval["approval_blocker"] is None
    assert approval["divergence"] is None
    assert candidate_detail["approval"]["divergence"] is None
    assert [s["adr_uuid"] for s in published["siblings"]] == [
        promoted["candidate"]
    ]


def test_competing_candidate_is_not_a_duplicate(
    client: TestClient,
    promoted: dict[str, str],
) -> None:
    """Ensure a differing candidate competes without ``duplicate_uuid``."""
    other = push(
        client,
        candidate(
            ADR,
            path=FILE,
            ref="feature/other",
            content=adr_text(ADR, body="We use a catalog and a queue."),
        ),
    ).json()
    as_user(client)

    published = get_detail(client, promoted["published"])
    competing = get_detail(client, other["adr_uuid"], "feature/other")

    assert "duplicate_uuid" not in _codes(published)
    assert "duplicate_uuid" not in _codes(competing)
    assert [
        (c["adr_uuid"], c["ref"])
        for c in published["approval"]["competing_candidates"]
    ] == [(other["adr_uuid"], "feature/other")]
    assert published["approval"]["divergence"] is None
    assert competing["approval"]["state"] == "changed_since_acceptance"
    assert competing["approval"]["approvable"] is True
    assert competing["approval"]["can_decide"] is True
    assert competing["approval"]["divergence"]["kind"] == "published_differs"


def test_divergent_published_content_stays_decidable(
    client: TestClient,
) -> None:
    """Ensure a published row with an accepted candidate can be decided."""
    pushed = push(client, candidate(ADR, path=FILE, ref=REF)).json()
    as_user(client)
    assert decide(client, pushed["adr_uuid"]).status_code == 201
    text = adr_text(ADR, body="Published differently.")
    sync_as_manager(client, {"platform": {FILE: text}})
    (published_id,) = _published(client)
    as_user(client)

    detail = get_detail(client, published_id)

    assert "duplicate_uuid" not in _codes(detail)
    approval = detail["approval"]
    assert approval["state"] == "changed_since_acceptance"
    assert approval["approvable"] is True
    assert approval["can_decide"] is True
    assert approval["divergence"]["kind"] == "published_not_accepted"
    assert decide(client, published_id).status_code == 201


def test_link_to_promoted_record_resolves_once(
    client: TestClient,
    promoted: dict[str, str],
) -> None:
    """Ensure a link to an ADR with a candidate resolves once."""
    linker = adr_text(LINKER, title="Replace the catalog").replace(
        "decision-date:", f"obsoletes: [{ADR}]\ndecision-date:"
    )
    files = {
        FILE: adr_text(ADR),
        "doc/decisions/2024-04-01-replace.md": linker,
    }
    sync_as_manager(client, {"platform": files})
    published = get_detail(client, promoted["published"])

    inbound = published["inbound_links"]

    assert [link["source_title"] for link in inbound] == ["Replace the catalog"]
    assert published["status"] == "obsoleted"
    assert _codes(published) == []


def test_second_file_with_an_indexed_uuid_is_not_indexed(
    client: TestClient,
    provider: PostgresStoreProvider,
) -> None:
    """Ensure the first file (by path) holds a UUID, the copy is queued."""
    copy = "doc/decisions/2024-03-02-copy.md"
    files = {FILE: adr_text(ADR), copy: adr_text(ADR)}
    sync_as_manager(client, {"platform": files})

    [held] = _published(client)
    with provider.unit_of_work() as store:
        [entry] = store.list_not_indexed(
            origin=IntakeKind.SYNC, visibility=EVERYTHING
        )

    detail = get_detail(client, held)
    assert detail["provenance"]["path"] == FILE
    assert "duplicate_uuid" not in _codes(detail)
    assert entry.key.path == copy
    assert entry.holder_uuid == ADR
    assert [r.code.value for r in entry.reasons] == ["duplicate_uuid"]
