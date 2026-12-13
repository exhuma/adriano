"""
Tests for drafts (``draft: true`` in the header), end to end.

A draft answers 409 ``draft`` whatever else holds, and its detail page
says why the caller cannot decide it. Removing the flag gives content
with a new digest that can be decided. A draft's links are listed but
leave the target's status unchanged, and draft errata have their own
count.
"""

import uuid

from fastapi.testclient import TestClient

from app.config import Settings
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.approval.support import (
    ClientFactory,
    adr_text,
    as_user,
    candidate,
    decide,
    push,
)
from tests.routers.approval.test_errata import TARGET, erratum_text
from tests.routers.conftest import adr, seed

_DRAFT = "draft: true\n"


def _draft_text(adr_uuid: uuid.UUID) -> str:
    """Render a draft ADR document."""
    return adr_text(adr_uuid).replace("---\n", f"---\n{_DRAFT}", 1)


def _push_draft(client: TestClient) -> str:
    """Push a draft candidate and return its UUID."""
    adr_uuid = uuid.uuid4()
    body = candidate(adr_uuid, content=_draft_text(adr_uuid))
    response = push(client, body)
    assert response.status_code == 201, response.text
    return str(adr_uuid)


def _approval(client: TestClient, record_id: str) -> dict[str, object]:
    """Read the approval block of a record's detail."""
    return client.get(f"/api/v1/ns/test/records/{record_id}").json()["approval"]


def test_draft_candidate_cannot_be_accepted(
    client: TestClient, router_settings: Settings
) -> None:
    """Ensure accepting a draft candidate answers 409 ``draft``."""
    record_id = _push_draft(client)
    as_user(client)

    response = decide(client, record_id)

    assert response.status_code == 409
    assert response.json()["code"] == "draft"


def test_draft_candidate_cannot_be_rejected(
    client: TestClient, router_settings: Settings
) -> None:
    """Ensure rejecting a draft candidate answers 409 ``draft``."""
    record_id = _push_draft(client)
    as_user(client)

    response = decide(client, record_id, "rejected")

    assert response.json()["code"] == "draft"


def test_detail_explains_why_a_draft_cannot_be_decided(
    client: TestClient, router_settings: Settings
) -> None:
    """Ensure the detail page blocks a reviewer with the ``draft`` code."""
    record_id = _push_draft(client)
    as_user(client)

    approval = _approval(client, record_id)

    assert (approval["can_decide"], approval["decide_blocked_code"]) == (
        False,
        "draft",
    )


def test_published_draft_cannot_be_decided(
    client: TestClient,
    provider: PostgresStoreProvider,
    router_settings: Settings,
) -> None:
    """Ensure a polled (published) draft answers 409 ``draft``."""
    with provider.lock_registration("central") as store:
        record_id = seed(store, content=adr(uuid.uuid4(), extra=_DRAFT))
    as_user(client)

    response = decide(client, str(record_id))

    assert response.json()["code"] == "draft"


def test_draft_erratum_cannot_be_decided(
    client: TestClient,
    provider: PostgresStoreProvider,
    router_settings: Settings,
) -> None:
    """Ensure a draft erratum answers 409 ``draft``."""
    target = uuid.uuid4()
    extra = f"erratum-for: {target}\ntype: editorial\n{_DRAFT}"
    with provider.lock_registration("central") as store:
        seed(store, content=adr(target))
        record_id = seed(
            store,
            path="doc/decisions/errata/2024-01-02-fix.md",
            content=adr(uuid.uuid4(), extra=extra, body="## Corrected text"),
        )
    as_user(client)

    response = decide(client, str(record_id))

    assert response.json()["code"] == "draft"


def test_draft_is_refused_before_the_policy_is_checked(
    make_client: ClientFactory,
) -> None:
    """Ensure ``draft`` wins over ``policy_missing``."""
    client = make_client(None)
    record_id = _push_draft(client)
    as_user(client)

    response = decide(client, record_id)

    assert response.json()["code"] == "draft"


def test_removing_the_flag_makes_the_content_decidable(
    client: TestClient, router_settings: Settings
) -> None:
    """Ensure the content without the flag can be accepted."""
    record_id = _push_draft(client)
    final = candidate(uuid.UUID(record_id))
    assert push(client, final).status_code == 200
    as_user(client)

    response = decide(client, record_id)

    assert response.status_code == 201


def test_draft_errata_have_their_own_count(
    client: TestClient,
    provider: PostgresStoreProvider,
    router_settings: Settings,
) -> None:
    """Ensure draft errata are counted apart, published or proposed."""
    final, draft, proposal = (uuid.uuid5(TARGET, n) for n in "fdp")
    with provider.lock_registration("central") as store:
        target = seed(store, content=adr(TARGET))
        for number, own in enumerate((final, draft)):
            text = erratum_text(own)
            if own == draft:
                text = text.replace("---\n", f"---\n{_DRAFT}", 1)
            seed(
                store,
                path=f"doc/decisions/errata/2024-04-0{number}-fix.md",
                content=text.encode(),
            )
    text = erratum_text(proposal).replace("---\n", f"---\n{_DRAFT}", 1)
    body = candidate(proposal, content=text, path="errata/proposal.md")
    assert push(client, body).status_code == 201

    detail = client.get(f"/api/v1/ns/test/records/{target}").json()

    summary = detail["errata_summary"]
    assert (summary["total"], summary["reported"]) == (1, 1)
    assert (summary["proposed"], summary["draft"]) == (0, 2)
    states = {e["adr_uuid"]: e["approval_state"] for e in detail["errata"]}
    assert states == {
        str(final): "pending",
        str(draft): "draft",
        str(proposal): "draft",
    }


def test_draft_obsoletes_is_listed_without_effect(
    client: TestClient,
    provider: PostgresStoreProvider,
    router_settings: Settings,
) -> None:
    """Ensure a draft's ``obsoletes`` leaves its target active."""
    target, replacement = uuid.uuid4(), uuid.uuid4()
    with provider.lock_registration("central") as store:
        seed(store, content=adr(target))
        seed(
            store,
            path="doc/decisions/2024-01-02-b.md",
            content=adr(replacement, extra=f"obsoletes: [{target}]\n{_DRAFT}"),
        )

    detail = client.get(f"/api/v1/ns/test/records/{target}").json()
    draft = client.get(f"/api/v1/ns/test/records/{replacement}").json()

    assert detail["status"] == "active"
    assert [
        (i["source_uuid"], i["draft"]) for i in detail["inbound_links"]
    ] == [(str(replacement), True)]
    assert draft["metadata"]["draft"] is True


def test_removing_the_flag_gives_the_link_its_effect(
    client: TestClient,
    provider: PostgresStoreProvider,
    router_settings: Settings,
) -> None:
    """Ensure the target is obsoleted once the flag is removed."""
    target, replacement = uuid.uuid4(), uuid.uuid4()
    path = "doc/decisions/2024-01-02-b.md"
    links = f"obsoletes: [{target}]\n"
    with provider.lock_registration("central") as store:
        seed(store, content=adr(target))
        seed(store, path=path, content=adr(replacement, extra=links + _DRAFT))
        seed(store, path=path, content=adr(replacement, extra=links))

    detail = client.get(f"/api/v1/ns/test/records/{target}").json()

    assert detail["status"] == "obsoleted"
    assert detail["inbound_links"][0]["draft"] is False
