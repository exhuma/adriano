"""
Shared helpers for the push intake, decision and diff router tests.

Every source has a push token (:func:`token_of`), stored by the fixtures
in ``tests/routers/approval/conftest.py``; the values are throwaway test
strings.
"""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response

from tests.auth_helpers import sign_in
from tests.routers.conftest import ROLES, get_detail, record_path
from tests.support.catalog import SpaceSpec
from tests.support.runner import Files, sync_files

#: The space ``test`` and its two sources.
TEST_SPACE = SpaceSpec(slug="test", sources=("central", "other"), roles=ROLES)
#: A second space with the source ``remote``.
SECOND_SPACE = SpaceSpec(slug="second", sources=("remote",), roles=ROLES)


def token_of(source: str) -> str:
    """
    Tell the push token of a source.

    :param source: Name of the source.
    :returns: The token.
    """
    return f"push-{source}-" + "a1" * 16


CENTRAL_TOKEN = token_of("central")
OTHER_TOKEN = token_of("other")


def adr_text(
    adr_uuid: uuid.UUID | str,
    *,
    title: str = "Use a catalog",
    body: str = "We use a catalog.",
) -> str:
    """
    Render an ADR document.

    :param adr_uuid: Frontmatter UUID.
    :param title: Title.
    :param body: Markdown body.
    :returns: The text (LF line endings).
    """
    return (
        f"---\nuuid: {adr_uuid}\ntitle: {title}\n"
        f"decision-date: 2024-03-01\n---\n{body}\n"
    )


def candidate(
    adr_uuid: uuid.UUID,
    *,
    content: str | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """
    Build a candidate request body.

    :param adr_uuid: ADR UUID.
    :param content: Document text (default: :func:`adr_text`).
    :param overrides: Fields to set (``None`` removes a field).
    :returns: The JSON body.
    """
    body: dict[str, Any] = {
        "project": "platform",
        "adr_uuid": str(adr_uuid),
        "ref": "feature/catalog",
        "content": content if content is not None else adr_text(adr_uuid),
        "path": "doc/decisions/2024-03-01-use-a-catalog.md",
    }
    body.update(overrides)
    return {k: v for k, v in body.items() if v is not None}


def push(
    client: TestClient,
    body: Any,
    *,
    token: str | None = CENTRAL_TOKEN,
    method: str = "PUT",
) -> Response:
    """
    Send a candidate with a push token.

    :param client: Test client (its session cookie is sent too, and
        ignored by intake).
    :param body: JSON body.
    :param token: Push token, ``None`` for no ``Authorization`` header.
    :param method: ``PUT`` or ``POST``.
    :returns: The response.
    """
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.request(
        method, "/api/v1/candidates", json=body, headers=headers
    )


def as_user(
    client: TestClient,
    *,
    sub: str = "rita",
    roles: tuple[str, ...] = ("adr-reviewer",),
    email: str | None = "rita@example.com",
) -> None:
    """
    Switch the client's session to another dev identity.

    :param client: Test client.
    :param sub: Subject.
    :param roles: Roles.
    :param email: Verified email.
    """
    sign_in(client, sub=sub, roles=roles, email=email, name=sub.title())


def decide(
    client: TestClient,
    record_id: str,
    action: str = "accepted",
    **extra: Any,
) -> Response:
    """
    Post a decision with the client's current identity.

    :param client: Test client.
    :param record_id: Record id.
    :param action: ``accepted`` or ``rejected``.
    :param extra: Further body fields (``comment``, ``expected_digest``).
    :returns: The response.
    """
    return client.post(
        f"{record_path(record_id)}/decisions",
        json={"action": action, **extra},
    )


def approval_of(
    client: TestClient, record_id: str, ref: str | None = None
) -> dict[str, object]:
    """
    Read the approval block of a record.

    :param client: Test client.
    :param record_id: The record id (UUID).
    :param ref: Candidate ref, ``None`` for the published record.
    :returns: The approval block.
    """
    approval = get_detail(client, record_id, ref)["approval"]
    assert isinstance(approval, dict)
    return approval


def sync_as_manager(client: TestClient, files: Files) -> None:
    """
    Read ``central``, then sign the client in as a manager.

    :param client: Test client.
    :param files: What the source holds.
    """
    sync_files(client, files)
    sign_in(client, roles=["manager"])
