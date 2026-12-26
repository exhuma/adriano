"""
Shared helpers for the push intake, decision and diff router tests.

:func:`catalog_yaml` renders a catalog with a pollable + pushable
filesystem registration ``central`` (scope ``platform``/``payments``),
a push-only ``other`` and a poll-only ``pollonly`` (which has a push
token but no push intake). Push tokens are set in the environment by
:func:`set_push_tokens`; the values are throwaway test strings.

The fixtures live in ``tests/routers/approval/conftest.py``.
"""

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.auth.dev import DEV_ISSUER
from app.config import Settings
from tests.auth_helpers import sign_in
from tests.routers.conftest import get_detail, record_path
from tests.support.ingest import poll_now

type ClientFactory = Callable[[str | None], TestClient]

CENTRAL_TOKEN = "push-central-" + "a1" * 16
OTHER_TOKEN = "push-other-" + "b2" * 16
POLLONLY_TOKEN = "push-pollonly-" + "c3" * 16

#: The ``approval_policies`` section used by default. Namespace
#: ``test`` names the policy ``global``; ``None`` omits the section, so
#: the reference is unknown and the policy missing.
POLICY = f"""
approval_policies:
  - id: global
    version: 3
    required: true
    reviewers:
      users: ["{DEV_ISSUER}|carol"]
      roles: [adr-reviewer]
    allow_self_approval: false
"""

#: Grants on every namespace: ``admin`` reads and operates,
#: ``adr-reader`` and ``adr-reviewer`` read.
ACCESS = """
access:
  read: [admin, adr-reader, adr-reviewer]
  operate: [admin]
"""


#: Namespace ``second`` and its pollable, pushable registration ``remote``.
SECOND_NAMESPACE = "  - id: second\n    title: Second\n"
REMOTE = """  - id: remote
    namespace: second
    type: filesystem
    root: {root}
    published_ref: local
    intake: [poll, push]
    push_tokens_env: [ADRIANO_PUSH_TOKEN_REMOTE]
"""


#: Namespace ``test`` and its registrations ``central`` (poll and
#: push), ``other`` (push only) and ``pollonly``; ``{second}`` adds
#: namespace ``second``.
SOURCES = """
namespaces:
  - id: test
    title: Test
    approval_policy: global
{test_access}{second}
sources:
  - id: central
    namespace: test
    type: filesystem
    root: {root}
    published_ref: local
    scope: {{projects: [platform, payments]}}
    intake: [poll, push]
    push_tokens_env: [ADRIANO_PUSH_TOKEN_CENTRAL]
  - id: other
    namespace: test
    type: filesystem
    root: {root}
    published_ref: local
    intake: [push]
    push_tokens_env: [ADRIANO_PUSH_TOKEN_OTHER]
  - id: pollonly
    namespace: test
    type: filesystem
    root: {root}
    published_ref: local
    push_tokens_env: [ADRIANO_PUSH_TOKEN_POLLONLY]
"""


@dataclass(frozen=True)
class CatalogExtra:
    """
    Entries added to the test catalog beside ``test``.

    :param second: Add namespace ``second`` and the registration
        ``remote`` in it; the value is the ``approval_policy`` line
        reference of the namespace (``""`` for none).
    :param namespaces: Namespace entries, appended to those of the
        ``namespaces`` section.
    :param sources: Registration entries, appended to those of the
        ``sources`` section.
    """

    second: str | None = None
    namespaces: str = ""
    sources: str = ""


def catalog_yaml(
    root: Path,
    policy: str | None = POLICY,
    *,
    access: str = ACCESS,
    namespace_access: Mapping[str, str] | None = None,
    extra: CatalogExtra | None = None,
) -> str:
    """
    Render the test catalog.

    :param root: Filesystem root shared by the registrations.
    :param policy: ``approval_policies`` section text, or ``None``.
    :param access: The top-level ``access`` section text.
    :param namespace_access: Flow-style ``access`` block per namespace
        id, e.g. ``{"test": "{read: [r]}"}``.
    :param extra: Further namespaces and registrations.
    :returns: The YAML text.
    """
    blocks = {
        namespace: f"    access: {block}\n"
        for namespace, block in (namespace_access or {}).items()
    }
    extra = extra or CatalogExtra()
    extra_namespace = remote = ""
    if extra.second is not None:
        extra_namespace = SECOND_NAMESPACE + blocks.get("second", "")
        if extra.second:
            extra_namespace += f"    approval_policy: {extra.second}\n"
        remote = REMOTE.format(root=root)
    sources = SOURCES.format(
        root=root,
        test_access=blocks.get("test", ""),
        second=extra_namespace + extra.namespaces,
    )
    return sources + remote + extra.sources + (policy or "") + access


def set_push_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Export the test push tokens.

    :param monkeypatch: Pytest monkeypatch.
    """
    monkeypatch.setenv("ADRIANO_PUSH_TOKEN_CENTRAL", CENTRAL_TOKEN)
    monkeypatch.setenv("ADRIANO_PUSH_TOKEN_OTHER", OTHER_TOKEN)
    monkeypatch.setenv("ADRIANO_PUSH_TOKEN_POLLONLY", POLLONLY_TOKEN)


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
        "source_id": "central",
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


def poll_as_admin(client: TestClient, settings: Settings) -> None:
    """
    Poll ``central`` inline and sign the client in as an admin.

    :param client: Test client.
    :param settings: Settings of the app under test.
    """
    poll_now(settings, "test", "central")
    sign_in(client, roles=["admin"])
