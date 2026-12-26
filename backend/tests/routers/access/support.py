"""
Shared data and helpers of the per-namespace access tests.

Namespace ``test`` (A; registrations ``central``, ``other``,
``pollonly``) grants ``read`` to ``reader-a`` and ``operate`` to
``operator-a``. Namespace ``second`` (B; registration ``remote``)
grants ``read`` to ``reader-b``. ``admin`` reads and operates both
through the top-level ``access`` block; ``nobody`` has no grant.

B holds a canary of every kind (:func:`seed_access`): a published
record with a candidate, a candidate-only draft, a decision, a Not
indexed entry and a registration with errors. Their UUIDs, titles,
paths, error texts and the decision's reviewer and comment are
recognisable (:data:`CANARIES`), so a response that leaks one of them,
in its body or a header, is found by :func:`leaks`.

Links cross the two namespaces: B's published record obsoletes A's,
another B record updates it and a B draft obsoletes it, and A's
record updates B's :data:`B_TARGET`. The reader of A gets placeholders
for these links (``restricted: true``), which name the namespace
``second`` and, for A's own link, the UUID written in A's document;
:func:`leaks` therefore skips those keys of a placeholder
(:data:`PLACEHOLDER_KEYS`) and scans the rest, and the tests check the
placeholders' exact content. A caller at the published level learns
the namespace of an outbound link's target only, which the document
names (:data:`PUBLISHED_PLACEHOLDER_KEYS`).

The fixtures live in ``tests/routers/access/conftest.py``.
"""

import datetime
import json
import uuid
from typing import Any, Unpack

from fastapi.testclient import TestClient
from httpx import Response

from app.domain.identity import AdrId
from app.domain.issues import IssueCode, error
from app.domain.visibility import Visibility
from app.storage.port import (
    CatalogStore,
    IntakeKind,
    NotIndexedKey,
    NotIndexedWrite,
    PollStatus,
    RecordState,
    RegistrationConfig,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.conftest import adr, seed
from tests.storage.conftest import DecisionOverrides, new_decision

A, B = "test", "second"
A_PUB = uuid.UUID("a0a0a0a0-0000-4000-8000-000000000001")
B_PUB = uuid.UUID("b0b0b0b0-0000-4000-8000-000000000001")
B_DRAFT = uuid.UUID("b0b0b0b0-0000-4000-8000-000000000002")
B_UPDATER = uuid.UUID("b0b0b0b0-0000-4000-8000-000000000004")
B_DORMANT = uuid.UUID("b0b0b0b0-0000-4000-8000-000000000005")
#: B's record that A's record updates: A's document names its UUID, so
#: the reader of A may see that UUID (not a canary), but nothing else.
B_TARGET = uuid.UUID("b0b0b0b0-0000-4000-8000-000000000006")
UNKNOWN = uuid.UUID("c0c0c0c0-0000-4000-8000-000000000003")
CANARY = "CANARY-B"
A_ERROR = "A-ERROR central is broken"
B_ERROR = f"{CANARY} remote is broken"
#: Who decided B's record and why.
B_REVIEWER = f"{CANARY}-reviewer"
B_REVIEWER_NAME = f"{CANARY} Reviewer"
B_COMMENT = f"{CANARY} comment"

#: Strings that must never reach a caller who cannot read B.
CANARIES = (
    str(B_PUB),
    str(B_DRAFT),
    str(B_UPDATER),
    str(B_DORMANT),
    CANARY,
    *'"second" "Second" "remote"'.split(),
)

ACCESS = "\naccess: {read: [admin], operate: [admin]}\n"
GRANTS = {
    A: "{read: [reader-a], operate: [operator-a]}",
    B: "{read: [reader-b]}",
}
A_SOURCES = ["central", "other", "pollonly"]
B_ENTRY = NotIndexedKey("remote", "platform", f"doc/{CANARY}-dup.md", "local")
A_ENTRY = NotIndexedKey("central", "platform", "doc/a-dup.md", "local")


def seed_records(provider: PostgresStoreProvider) -> None:
    """
    Publish A's record and B's records, candidates and decision.

    :param provider: Store provider.
    """
    with provider.lock_registration("central") as store:
        seed(
            store,
            content=adr(
                A_PUB, title="Alpha", extra=f"updates: [{B}:{B_TARGET}]\n"
            ),
        )
    with provider.lock_registration("remote") as store:
        seed(
            store,
            source_id="remote",
            content=adr(
                B_PUB,
                title=f"{CANARY} title",
                body=f"{CANARY}.",
                extra=f"obsoletes: [{A}:{A_PUB}]\n",
            ),
        )
        _seed_b_links(store)
        seed(
            store,
            source_id="remote",
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(B_PUB, title=f"{CANARY} candidate"),
        )
        seed(
            store,
            source_id="remote",
            path="doc/decisions/draft.md",
            ref="draft",
            kind=RecordState.CANDIDATE,
            content=adr(B_DRAFT, title=f"{CANARY} draft"),
        )
        accept_published(
            store,
            AdrId(B, B_PUB),
            actor_subject=B_REVIEWER,
            actor_display=B_REVIEWER_NAME,
            comment=B_COMMENT,
        )


def accept_published(
    store: CatalogStore,
    adr_id: AdrId,
    **overrides: Unpack[DecisionOverrides],
) -> None:
    """
    Accept the published row of an ADR.

    :param store: Store of a locked unit of work of the ADR's
        registration.
    :param adr_id: The ADR.
    :param overrides: Who decided and why, instead of the defaults of
        :func:`~tests.storage.conftest.new_decision`.
    """
    published = store.get_published(
        adr_id, visibility=Visibility.internal([adr_id.namespace])
    )
    assert published is not None
    store.append_decision(
        new_decision(published.id, published.digest, **overrides)
    )


def seed_access(provider: PostgresStoreProvider) -> None:
    """
    Store every row of A and B: records, entries and broken sources.

    :param provider: Store provider.
    """
    seed_records(provider)
    with provider.unit_of_work() as store:
        store.put_not_indexed(not_indexed_entry(B_ENTRY, B))
        store.put_not_indexed(not_indexed_entry(A_ENTRY, A))
    break_sources(provider)


def _seed_b_links(store: CatalogStore) -> None:
    """
    Publish B's target of A's link and B's other linkers of A.

    :param store: Store of ``remote``'s locked unit of work.
    """
    for adr_uuid, name, extra in (
        (B_TARGET, "target", ""),
        (B_UPDATER, "updater", f"updates: [{A}:{A_PUB}]\n"),
        (B_DORMANT, "dormant", f"draft: true\nobsoletes: [{A}:{A_PUB}]\n"),
    ):
        seed(
            store,
            source_id="remote",
            path=f"doc/decisions/{CANARY}-{name}.md",
            content=adr(adr_uuid, title=f"{CANARY} {name}", extra=extra),
        )


def not_indexed_entry(
    key: NotIndexedKey,
    namespace: str,
    holder: uuid.UUID | None = None,
) -> NotIndexedWrite:
    """
    Build a Not indexed entry that names the ADR holding its UUID.

    :param key: Location.
    :param namespace: Namespace of its registration.
    :param holder: The holding ADR; default: the published record of A
        or, in namespace B, of B.
    :returns: The entry.
    """
    if holder is None:
        holder = B_PUB if namespace == B else A_PUB
    return NotIndexedWrite(
        key=key,
        namespace=namespace,
        origin=IntakeKind.POLL,
        reasons=(error(IssueCode.DUPLICATE_UUID, f"{key.path} held"),),
        holder_uuid=holder,
    )


def break_sources(provider: PostgresStoreProvider) -> None:
    """
    Give ``central`` and ``remote`` a config error and a poll error.

    :param provider: Store provider.
    """
    errors = {"central": A_ERROR, "remote": B_ERROR}
    now = datetime.datetime.now(datetime.UTC)
    with provider.unit_of_work() as store:
        stored = store.list_registrations(
            visibility=Visibility.internal([A, B])
        )
        for namespace in (A, B):
            store.sync_registrations(
                namespace,
                [
                    RegistrationConfig(
                        id=row.id,
                        namespace=row.namespace,
                        type=row.type,
                        config=row.config,
                        enabled=row.enabled,
                        config_error=errors.get(row.id, row.config_error),
                    )
                    for row in stored
                    if row.namespace == namespace
                ],
            )
        for source_id, message in errors.items():
            store.update_poll_status(
                source_id, PollStatus.FAILED, now, {"message": message}
            )


def entry_path(key: NotIndexedKey) -> str:
    """
    Build the Not indexed entry path of a location.

    :param key: Location.
    :returns: The path with its query string.
    """
    return (
        f"/api/v1/not-indexed/entry?source_id={key.source_id}"
        f"&project={key.project}&path={key.path}&ref={key.ref}"
    )


#: The keys a placeholder (``restricted: true``) may carry about B, for
#: a reader of the viewed record's namespace.
PLACEHOLDER_KEYS = frozenset({"source_namespace", "target_namespace"})

#: The keys a placeholder may carry about B at the published level:
#: only an outbound link's target namespace, which the document names.
PUBLISHED_PLACEHOLDER_KEYS = frozenset({"target_namespace"})


def without_placeholder_keys(
    value: Any, allowed: frozenset[str] = PLACEHOLDER_KEYS
) -> Any:
    """
    Drop the allowed keys of every placeholder object from JSON.

    A placeholder (``restricted: true``) may name the hidden record's
    namespace (*allowed*). Everything else in it stays in the result,
    so a filled title or UUID is still found by the scan.

    :param value: A decoded JSON value.
    :param allowed: The keys to drop from a placeholder.
    :returns: The value without those keys.
    """
    if isinstance(value, dict):
        hidden = allowed if value.get("restricted") is True else ()
        return {
            key: without_placeholder_keys(item, allowed)
            for key, item in value.items()
            if key not in hidden
        }
    if isinstance(value, list):
        return [without_placeholder_keys(item, allowed) for item in value]
    return value


def leaks(
    response: Response,
    canaries: tuple[str, ...] = CANARIES,
    allowed: frozenset[str] = PLACEHOLDER_KEYS,
) -> list[str]:
    """
    Find canaries in a response, outside a placeholder's allowed keys.

    The body and every header are scanned.

    :param response: The response.
    :param canaries: The strings to look for; default: those of B.
    :param allowed: The keys of a placeholder that may name a hidden
        namespace; default: those a reader of the viewed record's
        namespace gets (:data:`PLACEHOLDER_KEYS`).
    :returns: The canaries it contains.
    """
    text = response.text
    if response.headers.get("content-type") == "application/json":
        text = json.dumps(without_placeholder_keys(response.json(), allowed))
    text += "".join(
        f"\n{name}: {value}" for name, value in response.headers.multi_items()
    )
    return [canary for canary in canaries if canary in text]


def swapped(
    response: Response,
    unknown: uuid.UUID,
    hidden: str,
    namespace: str = A,
) -> str:
    """
    Rewrite an unknown record's 404 body as if it named a hidden one.

    :param response: The 404 for *unknown* in *namespace*.
    :param unknown: The unknown UUID.
    :param hidden: The hidden record's ``namespace:uuid``.
    :param namespace: The namespace the unknown record was asked in.
    :returns: The body with the id swapped.
    """
    return response.text.replace(f"{namespace}:{unknown}", hidden)


def sources(client: TestClient) -> dict[str, dict[str, Any]]:
    """
    List the caller's sources.

    :param client: Test client.
    :returns: Source by id.
    """
    response = client.get("/api/v1/sources")
    assert response.status_code == 200, response.text
    return {source["id"]: source for source in response.json()}
