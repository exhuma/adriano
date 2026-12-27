"""
The approval block of a public record at the published level.

P's published record was accepted by a reviewer whose identity, comment
and provenance are canaries (:mod:`tests.routers.access.public.support`).
A caller who sees P only at the published level gets the outcome, the
same as a reader, but a redacted history and no way to decide; a reader
of P (``manager``) sees who decided and why. ``rita`` (holding the policy's
reviewer role) reads A but has no grant on P. A sign-off that a published
ADR names in its own frontmatter is published content, not a recorded
decision, and stays visible at the published level.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.domain.approval import NO_READ_REASON, NOT_SIGNED_IN_REASON
from app.domain.identity import AdrId
from app.storage.port import RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    P_ACTOR_DISPLAY,
    P_ACTOR_ID,
    P_COMMENT,
    P_PROVENANCE,
    P_PUB,
    P,
)
from tests.routers.approval.support import as_user
from tests.routers.conftest import adr, get_detail, record_path, seed
from tests.storage.conftest import EVERYTHING, new_decision

#: The members of a history item that say who decided and why.
REDACTED = (
    "actor_id",
    "actor_display",
    "comment",
    "provenance",
)

#: Callers who see P at the published level, by how they are made.
PUBLISHED_LEVEL = {
    "anonymous": None,
    "nobody": ("nobody", ("nobody",)),
    "rita": ("rita", ("adr-reviewer", "reader-a")),
}


def _as(client: TestClient, who: str) -> TestClient:
    """
    Make the client one of :data:`PUBLISHED_LEVEL`.

    :param client: The anonymous client.
    :param who: Key of :data:`PUBLISHED_LEVEL`.
    :returns: The client.
    """
    identity = PUBLISHED_LEVEL[who]
    if identity is not None:
        sub, roles = identity
        as_user(client, sub=sub, roles=roles)
    return client


@pytest.mark.parametrize("who", sorted(PUBLISHED_LEVEL))
def test_published_level_gets_the_outcome_without_who(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the history keeps the outcome and drops who decided and why."""
    client = _as(anonymous, who)

    approval = get_detail(client, P_PUB, space=P)["approval"]

    [event] = approval["history"]
    assert (approval["state"], approval["redacted"]) == ("accepted", True)
    assert (event["action"], event["current_digest"]) == ("accepted", True)
    assert event["digest"] == approval["digest"]
    assert [event[key] for key in REDACTED] == [None] * len(REDACTED)


def test_reader_sees_who_decided_and_why(anonymous: TestClient) -> None:
    """Ensure a reader of P gets the unredacted history."""
    as_user(anonymous, sub="manager", roles=("manager",))

    approval = get_detail(anonymous, P_PUB, space=P)["approval"]

    [event] = approval["history"]
    assert (approval["state"], approval["redacted"]) == ("accepted", False)
    assert (
        event["actor_id"],
        event["actor_display"],
        event["comment"],
        event["provenance"]["ref"],
    ) == (
        P_ACTOR_ID,
        P_ACTOR_DISPLAY,
        P_COMMENT,
        P_PROVENANCE,
    )


@pytest.mark.parametrize(
    ("who", "code", "reason"),
    [
        ("anonymous", "anonymous", NOT_SIGNED_IN_REASON),
        ("nobody", "not_eligible", NO_READ_REASON),
        ("rita", "not_eligible", NO_READ_REASON),
    ],
)
def test_nobody_decides_at_the_published_level(
    anonymous: TestClient,
    provider: PostgresStoreProvider,
    who: str,
    code: str,
    reason: str,
) -> None:
    """Ensure even a reviewer elsewhere cannot decide without read."""
    undecided = "d0d0d0d0-0000-4000-8000-0000000000ee"
    with provider.unit_of_work() as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/undecided.md",
            content=adr(undecided, title="Undecided"),
        )
    client = _as(anonymous, who)

    approval = get_detail(client, undecided, space=P)["approval"]

    assert approval["state"] == "pending"
    assert (
        approval["can_decide"],
        approval["decide_blocked_code"],
        approval["decide_blocked_reason"],
    ) == (False, code, reason)


def test_reviewer_without_read_on_p_finds_nothing_to_decide(
    anonymous: TestClient,
) -> None:
    """Ensure the decision endpoint agrees with ``can_decide``."""
    client = _as(anonymous, "rita")

    response = client.post(
        f"{record_path(P_PUB, space=P)}/decisions",
        json={"action": "rejected"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "record_not_found"


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_authored_sign_off_is_published_content(
    anonymous: TestClient, provider: PostgresStoreProvider, who: str
) -> None:
    """Ensure the sign-off a published ADR names stays visible."""
    signed = "d0d0d0d0-0000-4000-8000-0000000000ef"
    with provider.unit_of_work() as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/signed.md",
            content=adr(
                signed,
                title="Signed off",
                extra="signed-off-by: [author@example.com]\n",
            ),
        )

    response = _as(anonymous, who).get(record_path(signed, space=P))

    assert response.status_code == 200, response.text
    assert response.json()["legacy_signoff_unverified"] == [
        "author@example.com"
    ]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_search_shows_the_outcome_of_a_public_record(
    anonymous: TestClient, who: str
) -> None:
    """Ensure search derives the state from decisions it cannot show."""
    client = _as(anonymous, who)

    items = client.get("/api/v1/records").json()["items"]
    waiting = client.get("/api/v1/records?needs_approval=true").json()

    assert [(item["adr_uuid"], item["approval_state"]) for item in items] == [
        (str(P_PUB), "accepted")
    ]
    assert waiting["items"] == []


@pytest.mark.parametrize(
    ("decided", "published", "state"),
    [
        (RecordState.CANDIDATE, "Another text", "pending"),
        (RecordState.CANDIDATE, "Accepted text", "accepted"),
        (RecordState.PUBLISHED, "Another text", "changed_since_acceptance"),
    ],
)
def test_only_decisions_on_published_text_are_visible(
    anonymous: TestClient,
    provider: PostgresStoreProvider,
    decided: RecordState,
    published: str,
    state: str,
) -> None:
    """Ensure an accepted proposal does not show in search or history."""
    changed = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000f0")
    adr_id = AdrId(P, changed)
    ref = "local" if decided is RecordState.PUBLISHED else "feature"
    with provider.unit_of_work() as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/changed.md",
            ref=ref,
            kind=decided,
            content=adr(changed, title="Accepted text"),
        )
        row = (
            store.get_published(adr_id, visibility=EVERYTHING)
            if decided is RecordState.PUBLISHED
            else store.get_candidate(adr_id, ref, visibility=EVERYTHING)
        )
        assert row is not None
        store.append_decision(
            new_decision(
                adr_id,
                row.digest,
                provenance={"kind": decided.value},
            )
        )
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/changed.md",
            content=adr(changed, title=published),
        )

    approval = get_detail(anonymous, changed, space=P)["approval"]
    items = anonymous.get("/api/v1/records").json()["items"]

    history = [event["digest"] for event in approval["history"]]
    assert history == ([row.digest] if state != "pending" else [])
    assert approval["state"] == state
    assert {i["adr_uuid"]: i["approval_state"] for i in items}[
        str(changed)
    ] == state
