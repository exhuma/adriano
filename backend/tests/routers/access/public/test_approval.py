"""
The approval block of a public record at the published level.

P's published record was accepted by a reviewer whose identity, comment
and provenance are canaries (:mod:`tests.routers.access.public.support`).
A caller who sees P only at the published level gets the outcome, the
same as a reader, but a redacted history and no way to decide; a reader
of P (``admin``) sees who decided and why. ``carol`` (a reviewer user of
the policy) and ``rita`` (holding its reviewer role) read A but have no
grant on P. A sign-off that a published ADR names in its own
frontmatter is published content, not a recorded decision, and stays
visible at the published level.
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.domain.approval import NO_READ_REASON, NOT_SIGNED_IN_REASON
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    P_ACTOR_DISPLAY,
    P_ACTOR_ISSUER,
    P_ACTOR_SUBJECT,
    P_COMMENT,
    P_PROVENANCE,
    P_PUB,
    REVIEWERS,
    P,
)
from tests.routers.approval.support import as_user
from tests.routers.conftest import adr, record_path, seed

#: The members of a history item that say who decided and why.
REDACTED = (
    "actor_issuer",
    "actor_subject",
    "actor_display",
    "comment",
    "provenance",
)

#: Callers who see P at the published level, by how they are made.
PUBLISHED_LEVEL = {
    "anonymous": None,
    "nobody": ("nobody", ("nobody",)),
    "carol": ("carol", ("reader-a",)),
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


def _approval(client: TestClient, adr_uuid: object = P_PUB) -> dict[str, Any]:
    """
    Read the approval block of a record of P.

    :param client: Test client.
    :param adr_uuid: The record's UUID.
    :returns: The block.
    """
    response = client.get(record_path(adr_uuid, namespace=P))
    assert response.status_code == 200, response.text
    return response.json()["approval"]


@pytest.mark.parametrize("who", sorted(PUBLISHED_LEVEL))
def test_published_level_gets_the_outcome_without_who(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the history keeps the outcome and drops who decided and why."""
    approval = _approval(_as(anonymous, who))

    [event] = approval["history"]
    assert (approval["state"], approval["redacted"]) == ("accepted", True)
    assert (event["action"], event["current_digest"]) == ("accepted", True)
    assert (event["policy_id"], event["policy_version"]) == ("global", 3)
    assert event["digest"] == approval["digest"]
    assert [event[key] for key in REDACTED] == [None] * len(REDACTED)


def test_reader_sees_who_decided_and_why(anonymous: TestClient) -> None:
    """Ensure a reader of P gets the unredacted history."""
    as_user(anonymous, sub="admin", roles=("admin",))

    approval = _approval(anonymous)

    [event] = approval["history"]
    assert (approval["state"], approval["redacted"]) == ("accepted", False)
    assert (
        event["actor_issuer"],
        event["actor_subject"],
        event["actor_display"],
        event["comment"],
        event["provenance"]["ref"],
    ) == (
        P_ACTOR_ISSUER,
        P_ACTOR_SUBJECT,
        P_ACTOR_DISPLAY,
        P_COMMENT,
        P_PROVENANCE,
    )


@pytest.mark.parametrize(
    ("who", "code", "reason"),
    [
        ("anonymous", "anonymous", NOT_SIGNED_IN_REASON),
        ("nobody", "not_eligible", NO_READ_REASON),
        ("carol", "not_eligible", NO_READ_REASON),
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
    """Ensure even a reviewer of the policy cannot decide without read."""
    undecided = "d0d0d0d0-0000-4000-8000-0000000000ee"
    with provider.lock_registration("opensrc") as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/undecided.md",
            content=adr(undecided, title="Undecided"),
        )

    approval = _approval(_as(anonymous, who), undecided)

    assert approval["state"] == "pending"
    assert (
        approval["can_decide"],
        approval["decide_blocked_code"],
        approval["decide_blocked_reason"],
    ) == (False, code, reason)


@pytest.mark.parametrize("who", ["carol", "rita"])
def test_reviewer_without_read_on_p_finds_nothing_to_decide(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the decision endpoint agrees with ``can_decide``."""
    client = _as(anonymous, who)

    response = client.post(
        f"{record_path(P_PUB, namespace=P)}/decisions",
        json={"action": "rejected"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "record_not_found"


@pytest.mark.parametrize("who", sorted(PUBLISHED_LEVEL))
def test_published_level_names_no_reviewer(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the policy summary and the reasons name no user or role."""
    approval = _approval(_as(anonymous, who))

    assert sorted(approval["policy"]) == [
        "allow_self_approval",
        "id",
        "required",
        "status",
        "version",
    ]
    text = json.dumps(approval)
    assert [name for name in REVIEWERS if name in text] == []


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_authored_sign_off_is_published_content(
    anonymous: TestClient, provider: PostgresStoreProvider, who: str
) -> None:
    """Ensure the sign-off a published ADR names stays visible."""
    signed = "d0d0d0d0-0000-4000-8000-0000000000ef"
    with provider.lock_registration("opensrc") as store:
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

    response = _as(anonymous, who).get(record_path(signed, namespace=P))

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
