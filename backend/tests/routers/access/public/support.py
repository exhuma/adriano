"""
Shared data and helpers of the public namespace tests.

Namespace ``open`` (P, registration ``opensrc``) is public; ``test``
(A) and ``second`` (B) stay private, with the data of
:mod:`tests.routers.access.support`. P holds a published record with
an accepted decision, a candidate of it, a candidate-only draft, a Not
indexed entry and a poll error. Only the published record and the
outcome of its decision are visible at the published level, so the
rest of P carries the canary :data:`P_HIDDEN`, the record's source
location is a canary (:data:`P_SOURCE_URL`), and the decision's
reviewer, display name, comment and provenance carry canaries of their
own (:data:`DECISION_CANARIES`). Every canary of A and B, and the
reviewers the approval policy lists (:data:`REVIEWERS`), must stay
hidden as well: :data:`PRIVATE` holds them all.

:func:`public_catalog` renders the catalog and :func:`seed_open` stores
P's rows; :func:`link_to_p` adds the records of B and A that link to
P's record (:data:`LINKERS_OF_P`). The fixtures live in
``tests/routers/access/public/conftest.py``.
"""

import datetime
import uuid
from collections.abc import Mapping
from pathlib import Path

from httpx import Response

from app.auth.dev import DEV_ISSUER
from app.domain.identity import AdrId
from app.services.ingest import (
    IncomingDocument,
    ingest_document,
    prepare_document,
)
from app.storage.port import (
    CatalogStore,
    NotIndexedKey,
    PollStatus,
    RecordState,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.support import (
    A_ERROR,
    A_PUB,
    ACCESS,
    B_DRAFT,
    B_PUB,
    CANARIES,
    CANARY,
    GRANTS,
    PUBLISHED_PLACEHOLDER_KEYS,
    UNKNOWN,
    B,
    accept_published,
    leaks,
    not_indexed_entry,
)
from tests.routers.approval.support import CatalogExtra, catalog_yaml
from tests.routers.conftest import adr, record_path, seed

P = "open"
P_PUB = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000001")
P_DRAFT = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000002")
P_HIDDEN = "OPEN-HIDDEN"
P_TITLE = "Open decision"
P_ENTRY = NotIndexedKey(
    "opensrc", "platform", f"doc/{P_HIDDEN}-dup.md", "local"
)
#: Where P's published record was read from: a server path, hidden at
#: the published level.
P_SOURCE_URL = "/srv/OPEN-SOURCE-ROOT/doc/decisions/2024-01-01-a.md"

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

#: The records of B and A that update and obsolete P's record, and the
#: title of A's.
B_TO_P = uuid.UUID("b0b0b0b0-0000-4000-8000-0000000000d1")
A_TO_P = uuid.UUID("a0a0a0a0-0000-4000-8000-0000000000d1")
A_TO_P_TITLE = "ALPHA-TO-OPEN"
#: Registration, UUID, title and link of each linker of P's record.
LINKERS_OF_P = (
    ("remote", B_TO_P, f"{CANARY} to open", "updates"),
    ("central", A_TO_P, A_TO_P_TITLE, "obsoletes"),
)

#: The hidden rows and decision details of P, and the reviewers of its
#: policy: what the published level of P never shows.
PUBLISHED_LEVEL = (
    P_HIDDEN,
    str(P_DRAFT),
    P_SOURCE_URL,
    *DECISION_CANARIES,
    *REVIEWERS,
)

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
    str(A_TO_P),
    A_TO_P_TITLE,
    str(B_TO_P),
    *PUBLISHED_LEVEL,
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
    access: {{public: {public}}}
"""
OPEN_SOURCE = """  - id: opensrc
    namespace: open
    type: filesystem
    root: {root}
    published_ref: local
"""


def public_catalog(
    root: Path,
    *,
    public: bool = True,
    grants: Mapping[str, str] = GRANTS,
) -> str:
    """
    Render the catalog of A and B plus the namespace P.

    :param root: Filesystem root shared by the registrations.
    :param public: Whether P is public; ``False`` keeps every
        registration but makes P visible to nobody but ``admin``.
    :param grants: The ``access`` block of A and B, by namespace.
    :returns: The YAML text.
    """
    return catalog_yaml(
        root,
        access=ACCESS,
        namespace_access=grants,
        extra=CatalogExtra(
            second="global",
            namespaces=OPEN_NAMESPACE.format(public=str(public).lower()),
            sources=OPEN_SOURCE.format(root=root),
        ),
    )


def _publish(store: CatalogStore) -> None:
    """
    Publish P's record, read from :data:`P_SOURCE_URL`.

    :param store: Store of ``opensrc``'s locked unit of work.
    """
    document = IncomingDocument(
        source_id="opensrc",
        namespace=P,
        project="platform",
        path="doc/decisions/2024-01-01-a.md",
        ref="local",
        content=adr(P_PUB, title=P_TITLE),
        change_token="1:1",
        source_url=P_SOURCE_URL,
    )
    ingest_document(store, prepare_document(document), RecordState.PUBLISHED)


def seed_open(provider: PostgresStoreProvider) -> None:
    """
    Store P's published record, its hidden rows, entry and poll error.

    :param provider: Store provider.
    """
    with provider.lock_registration("opensrc") as store:
        _publish(store)
        accept_published(
            store,
            AdrId(P, P_PUB),
            actor_issuer=P_ACTOR_ISSUER,
            actor_subject=P_ACTOR_SUBJECT,
            actor_display=P_ACTOR_DISPLAY,
            actor_email=P_ACTOR_EMAIL,
            comment=P_COMMENT,
            policy_version=3,
            provenance={"kind": "published", "ref": P_PROVENANCE},
        )
        seed(
            store,
            source_id="opensrc",
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(P_PUB, title=f"{P_HIDDEN} candidate"),
        )
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/draft.md",
            ref="draft",
            kind=RecordState.CANDIDATE,
            content=adr(P_DRAFT, title=f"{P_HIDDEN} draft"),
        )
    with provider.unit_of_work() as store:
        store.put_not_indexed(not_indexed_entry(P_ENTRY, P, P_PUB))
        store.update_poll_status(
            "opensrc",
            PollStatus.FAILED,
            datetime.datetime.now(datetime.UTC),
            {"message": f"{P_HIDDEN} opensrc is broken"},
        )


def link_to_p(provider: PostgresStoreProvider) -> None:
    """
    Publish the records of B and A that link to P's record.

    :param provider: Store provider.
    """
    for source_id, adr_uuid, title, link in LINKERS_OF_P:
        with provider.lock_registration(source_id) as store:
            seed(
                store,
                source_id=source_id,
                path="doc/decisions/to-open.md",
                content=adr(
                    adr_uuid, title=title, extra=f"{link}: [{P}:{P_PUB}]\n"
                ),
            )


def private_leaks(response: Response) -> list[str]:
    """
    Find what a published-level caller must not see in a response.

    A placeholder may name the namespace of an outbound link's target,
    never that of a linker (:data:`PUBLISHED_PLACEHOLDER_KEYS`).

    :param response: The response.
    :returns: The canaries it contains.
    """
    return leaks(response, PRIVATE, PUBLISHED_PLACEHOLDER_KEYS)
