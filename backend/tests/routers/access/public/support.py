"""
Shared data and helpers of the public namespace tests.

Namespace ``open`` (P, registration ``opensrc``) is public; ``test``
(A) and ``second`` (B) stay private, with the data of
:mod:`tests.routers.access.support`. P holds a published record with
an accepted decision, a candidate of it, a candidate-only draft, a Not
indexed entry and a poll error. Only the published record and the
outcome of its decision are visible at the published level, so the
rest of P carries the canary :data:`P_HIDDEN`, and the decision's
reviewer, display name, comment and provenance carry canaries of their
own (:data:`DECISION_CANARIES`). Every canary of A and B, and the
reviewers the approval policy lists (:data:`REVIEWERS`), must stay
hidden as well: :data:`PRIVATE` holds them all.

The fixtures live in ``tests/routers/access/public/conftest.py``.
"""

import uuid

from httpx import Response

from app.auth.dev import DEV_ISSUER
from app.storage.port import NotIndexedKey
from tests.routers.access.support import (
    A_ERROR,
    A_PUB,
    B_DRAFT,
    B_PUB,
    CANARIES,
    UNKNOWN,
    B,
    leaks,
)
from tests.routers.conftest import record_path

P = "open"
P_PUB = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000001")
P_DRAFT = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000002")
P_HIDDEN = "OPEN-HIDDEN"
P_TITLE = "Open decision"
P_ENTRY = NotIndexedKey(
    "opensrc", "platform", f"doc/{P_HIDDEN}-dup.md", "local"
)

#: Who accepted P's record and why: hidden at the published level.
P_ACTOR_ISSUER = "https://open-actor-issuer.example.com"
P_ACTOR_SUBJECT = "OPEN-ACTOR-SUBJECT"
P_ACTOR_DISPLAY = "OPEN-ACTOR-DISPLAY"
P_ACTOR_EMAIL = "open-actor-email@example.com"
P_COMMENT = "OPEN-COMMENT"
P_PROVENANCE = "OPEN-PROVENANCE"
DECISION_CANARIES = (
    P_ACTOR_ISSUER,
    P_ACTOR_SUBJECT,
    P_ACTOR_DISPLAY,
    P_ACTOR_EMAIL,
    P_COMMENT,
    P_PROVENANCE,
)

#: The reviewer user and role of the approval policy ``global``, which
#: P is decided under.
REVIEWERS = (f"{DEV_ISSUER}|carol", "carol", "adr-reviewer")

#: Strings of A, B and the hidden rows and decision details of P that
#: must never reach a caller who sees P at the published level only.
PRIVATE = (
    *CANARIES,
    str(A_PUB),
    "Alpha",
    A_ERROR,
    '"test"',
    '"Test"',
    '"central"',
    '"pollonly"',
    P_HIDDEN,
    str(P_DRAFT),
    *DECISION_CANARIES,
    *REVIEWERS,
)

#: Rows hidden at the published level, each with its unknown
#: counterpart in the same namespace.
HIDDEN_GETS = (
    (record_path(A_PUB), record_path(UNKNOWN)),
    (record_path(B_PUB, namespace=B), record_path(UNKNOWN, namespace=B)),
    (record_path(B_DRAFT, namespace=B), record_path(UNKNOWN, namespace=B)),
    (
        record_path(P_PUB, "feature", namespace=P),
        record_path(UNKNOWN, "feature", namespace=P),
    ),
    (record_path(P_DRAFT, namespace=P), record_path(UNKNOWN, namespace=P)),
)

OPEN_NAMESPACE = """  - id: open
    title: Open
    approval_policy: global
    access: {public: true}
"""
OPEN_SOURCE = """  - id: opensrc
    namespace: open
    type: filesystem
    root: {root}
    published_ref: local
"""


def private_leaks(response: Response) -> list[str]:
    """
    Find what a published-level caller must not see in a response.

    :param response: The response.
    :returns: The canaries it contains.
    """
    return leaks(response, PRIVATE)


def same_as_unknown(hidden: Response, unknown: Response, path: str) -> bool:
    """
    Tell whether a hidden row's 404 is the unknown row's, but for its id.

    :param hidden: The answer for the hidden row.
    :param unknown: The answer for :data:`UNKNOWN` in the same namespace.
    :param path: The hidden row's path (its UUID is the fifth segment
        after the leading slash).
    :returns: Whether the bodies match.
    """
    hidden_uuid = path.split("/")[6]
    expected = unknown.text.replace(str(UNKNOWN), hidden_uuid)
    return hidden.status_code == 404 and hidden.text == expected
