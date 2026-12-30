"""
Shared data and helpers of the public space tests.

Space ``open`` (P, source ``opensrc``) is public; ``test``
(A) and ``second`` (B) stay private, with the data of
:mod:`tests.routers.access.support`. P holds a published record with
an accepted decision, a candidate of it, a candidate-only draft, a Not
indexed entry and a failed sync. Only the published record and the
outcome of its decision are visible at the published level, so the
rest of P carries the canary :data:`P_HIDDEN`, the record's source
location is a canary (:data:`P_SOURCE_URL`), and the decision's
reviewer, display name, comment and provenance carry canaries of their
own (:data:`DECISION_CANARIES`). Every canary of A and B must stay
hidden as well: :data:`PRIVATE` holds them all.

:func:`seed_open` stores P's rows; :func:`link_to_p` adds the records of
B and A that link to P's record (:data:`LINKERS_OF_P`). The fixtures live in
``tests/routers/access/public/conftest.py``.
"""

import uuid

from httpx import Response

from app.domain.identity import AdrId
from app.services.ingest import (
    IncomingDocument,
    ingest_document,
    prepare_document,
)
from app.storage.port import (
    CatalogStore,
    NotIndexedKey,
    RecordState,
)
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.support import (
    A_ERROR,
    A_PUB,
    CANARIES,
    CANARY,
    PUBLISHED_PLACEHOLDER_KEYS,
    accept_published,
    leaks,
    not_indexed_entry,
)
from tests.routers.conftest import adr, seed
from tests.support.catalog import SpaceSpec
from tests.support.catalog import source_id as id_of
from tests.support.runner import fail_sync

P = "open"
P_PUB = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000001")
P_DRAFT = uuid.UUID("d0d0d0d0-0000-4000-8000-000000000002")
P_HIDDEN = "OPEN-HIDDEN"
P_TITLE = "Open decision"
P_ENTRY = NotIndexedKey(
    id_of("opensrc"), "platform", f"doc/{P_HIDDEN}-dup.md", "local"
)
#: Where P's published record was read from: a server path, hidden at
#: the published level.
P_SOURCE_URL = "/srv/OPEN-SOURCE-ROOT/doc/decisions/2024-01-01-a.md"

#: Who accepted P's record and why: hidden at the published level.
P_ACTOR_ID = "OPEN-ACTOR-ID"
P_ACTOR_DISPLAY = "OPEN-ACTOR-DISPLAY"
P_ACTOR_EMAIL = "open-actor-email@example.com"
P_COMMENT = "OPEN-COMMENT"
P_PROVENANCE = "OPEN-PROVENANCE"
DECISION_CANARIES = (
    P_ACTOR_ID,
    P_ACTOR_DISPLAY,
    P_ACTOR_EMAIL,
    P_COMMENT,
    P_PROVENANCE,
)

#: The records of B and A that update and obsolete P's record, and the
#: title of A's.
B_TO_P = uuid.UUID("b0b0b0b0-0000-4000-8000-0000000000d1")
A_TO_P = uuid.UUID("a0a0a0a0-0000-4000-8000-0000000000d1")
A_TO_P_TITLE = "ALPHA-TO-OPEN"
#: Source, UUID, title and link of each linker of P's record.
LINKERS_OF_P = (
    ("remote", B_TO_P, f"{CANARY} to open", "updates"),
    ("central", A_TO_P, A_TO_P_TITLE, "obsoletes"),
)

#: The hidden rows and decision details of P: what the published level
#: never shows.
PUBLISHED_LEVEL = (
    P_HIDDEN,
    str(P_DRAFT),
    P_SOURCE_URL,
    *DECISION_CANARIES,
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
    str(A_TO_P),
    A_TO_P_TITLE,
    str(B_TO_P),
    *PUBLISHED_LEVEL,
)

SPACE_P = SpaceSpec(
    slug=P,
    sources=("opensrc",),
    roles={"manager": ("manage",)},
    visibility="public",
)


def _publish(store: CatalogStore) -> None:
    """
    Publish P's record, read from :data:`P_SOURCE_URL`.

    :param store: Store of the unit of work.
    """
    document = IncomingDocument(
        source_id=id_of("opensrc"),
        space=P,
        project="platform",
        path="doc/decisions/2024-01-01-a.md",
        ref="local",
        read=lambda: adr(P_PUB, title=P_TITLE),
        change_token="1:1",
        source_url=P_SOURCE_URL,
    )
    ingest_document(store, prepare_document(document), RecordState.PUBLISHED)


def seed_open(provider: PostgresStoreProvider) -> None:
    """
    Store P's published record, its hidden rows, entry and failed sync.

    :param provider: Store provider.
    """
    with provider.unit_of_work() as store:
        _publish(store)
        accept_published(
            store,
            AdrId(P, P_PUB),
            actor_id=P_ACTOR_ID,
            actor_display=P_ACTOR_DISPLAY,
            actor_email=P_ACTOR_EMAIL,
            comment=P_COMMENT,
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
    fail_sync("opensrc", f"{P_HIDDEN} opensrc is broken")


def link_to_p(provider: PostgresStoreProvider) -> None:
    """
    Publish the records of B and A that link to P's record.

    :param provider: Store provider.
    """
    for source_id, adr_uuid, title, link in LINKERS_OF_P:
        with provider.unit_of_work() as store:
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

    A placeholder may name the space of an outbound link's target,
    never that of a linker (:data:`PUBLISHED_PLACEHOLDER_KEYS`).

    :param response: The response.
    :returns: The canaries it contains.
    """
    return leaks(response, PRIVATE, PUBLISHED_PLACEHOLDER_KEYS)
