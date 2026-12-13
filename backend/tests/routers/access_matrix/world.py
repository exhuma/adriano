"""
The catalog and the callers of the access matrix, built once.

Two apps share one database: :attr:`Catalog.PUBLIC` reads the catalog
of :func:`tests.routers.access.public.support.public_catalog`, where P
is public, and :attr:`Catalog.PRIVATE` the same catalog with P private,
so that anonymous callers and callers without a grant see nothing. Both
apps sync the same registrations, so neither undoes the other's sync.

Each of P, A and B holds a published ADR, a candidate of it and a
decision with a reviewer, a display name and a comment: the rows of
:func:`~tests.routers.access.support.seed_access` and
:func:`~tests.routers.access.public.support.seed_open`, plus A's
candidate and decision (:data:`A_SECRETS`). A record of B updates P's
and one of A obsoletes it (:data:`LINKERS_OF_P`), so P's record shows
placeholders for linkers the published level must not name.
:data:`CANARIES_FOR` lists what each caller must never get, and
:data:`PLACEHOLDER_KEYS_FOR` where a placeholder may still name a
namespace the caller cannot read.

The callers sign in once; :meth:`World.send` sends their session
cookie and remembers every answer, so each request of the matrix is
sent once whatever the number of tests that check it. A poll started
by the matrix never runs: it would rewrite the rows the other cases
read, and the matrix checks who may start one, not the poll.
"""

import contextlib
import enum
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.routers import sources as sources_router
from app.storage.port import RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import SESSION_COOKIE, client_factory, sign_in
from tests.conftest import build_test_settings
from tests.routers.access.public.support import (
    P_PUB,
    PRIVATE,
    PUBLISHED_LEVEL,
    P,
    public_catalog,
    seed_open,
)
from tests.routers.access.support import (
    A_PUB,
    CANARIES,
    CANARY,
    PLACEHOLDER_KEYS,
    PUBLISHED_PLACEHOLDER_KEYS,
    A,
    seed_access,
)
from tests.routers.conftest import adr, seed
from tests.storage.conftest import new_decision, truncate_all

#: Who decided A's record and why, and the title of its candidate:
#: hidden from every caller who cannot read A.
A_REVIEWER = "ALPHA-REVIEWER"
A_REVIEWER_NAME = "ALPHA-REVIEWER-NAME"
A_COMMENT = "ALPHA-COMMENT"
A_CANDIDATE = "ALPHA-CANDIDATE"
A_SECRETS = (A_REVIEWER, A_REVIEWER_NAME, A_COMMENT, A_CANDIDATE)

#: The records of B and A that update and obsolete P's, and A's title.
B_TO_P = uuid.UUID("b0b0b0b0-0000-4000-8000-0000000000d1")
A_TO_P = uuid.UUID("a0a0a0a0-0000-4000-8000-0000000000d1")
A_TO_P_TITLE = "ALPHA-TO-OPEN"
#: Registration, UUID, title and link of each linker of P's record.
LINKERS_OF_P = (
    ("remote", B_TO_P, f"{CANARY} to open", "updates"),
    ("central", A_TO_P, A_TO_P_TITLE, "obsoletes"),
)


class Caller(enum.StrEnum):
    """The callers of the matrix."""

    ANONYMOUS = "anonymous"
    NOBODY = "nobody"
    READER_A = "reader-a"
    ADMIN = "admin"


class Catalog(enum.StrEnum):
    """The two apps: P public, or P private."""

    PUBLIC = "public"
    PRIVATE = "private"


#: Subject and roles of each caller who signs in.
IDENTITIES: Mapping[Caller, tuple[str, tuple[str, ...]]] = {
    Caller.NOBODY: ("nobody", ("nobody",)),
    Caller.READER_A: ("reader", ("reader-a",)),
    Caller.ADMIN: ("admin", ("admin",)),
}

#: What each caller must never get. Anonymous callers and callers
#: without a grant see P at the published level only; the reader of A
#: sees A fully and P at the published level (the mixed case); the
#: admin sees everything.
CANARIES_FOR: Mapping[Caller, tuple[str, ...]] = {
    Caller.ANONYMOUS: (*PRIVATE, *A_SECRETS, str(A_TO_P), A_TO_P_TITLE),
    Caller.NOBODY: (*PRIVATE, *A_SECRETS, str(A_TO_P), A_TO_P_TITLE),
    Caller.READER_A: (*CANARIES, *PUBLISHED_LEVEL, str(B_TO_P)),
    Caller.ADMIN: (),
}

#: The keys of a placeholder that may name a namespace the caller
#: cannot read. Anonymous callers and callers without a grant see P at
#: the published level: only an outbound link's target namespace, which
#: P's document names. The reader of A is also a reader of the
#: namespace it views A's records in.
PLACEHOLDER_KEYS_FOR: Mapping[Caller, frozenset[str]] = {
    Caller.ANONYMOUS: PUBLISHED_PLACEHOLDER_KEYS,
    Caller.NOBODY: PUBLISHED_PLACEHOLDER_KEYS,
    Caller.READER_A: PLACEHOLDER_KEYS,
    Caller.ADMIN: PLACEHOLDER_KEYS,
}


@dataclass(frozen=True, slots=True)
class Request:
    """
    One request of the matrix.

    :param method: HTTP method.
    :param url: Path and query string.
    :param body: JSON body, if any.
    :param signs_out: Whether the request ends the session it is sent
        with; it then gets a session of its own.
    """

    method: str
    url: str
    body: Mapping[str, Any] | None = None
    signs_out: bool = False


@dataclass
class World:
    """
    The apps, the callers' sessions and the answers sent so far.

    :param clients: A client of each app; its cookie jar stays empty.
    :param cookies: The session cookie of each caller who signs in.
    :param answers: The answer of each request already sent.
    """

    clients: Mapping[Catalog, TestClient]
    cookies: Mapping[Caller, str]
    answers: dict[tuple[Catalog, Caller, str, str], Response] = field(
        default_factory=dict
    )

    def send(
        self,
        caller: Caller,
        request: Request,
        catalog: Catalog = Catalog.PUBLIC,
    ) -> Response:
        """
        Send a request as a caller, or return its earlier answer.

        :param caller: Who sends it.
        :param request: The request.
        :param catalog: The app that answers it.
        :returns: The response.
        """
        key = (catalog, caller, request.method, request.url)
        if key not in self.answers:
            self.answers[key] = self._send(caller, request, catalog)
        return self.answers[key]

    def _send(
        self, caller: Caller, request: Request, catalog: Catalog
    ) -> Response:
        """
        Send a request with the caller's session cookie, if any.

        :param caller: Who sends it.
        :param request: The request.
        :param catalog: The app that answers it.
        :returns: The response.
        """
        client = self.clients[catalog]
        cookie = self.cookies.get(caller)
        if cookie is not None and request.signs_out:
            cookie = _sign_in(client, caller)
        headers = {} if cookie is None else {"Cookie": _cookie(cookie)}
        response = client.request(
            request.method, request.url, json=request.body, headers=headers
        )
        client.cookies.clear()
        return response


def _cookie(value: str) -> str:
    """
    Render the ``Cookie`` header of a session.

    :param value: The session cookie value.
    :returns: The header value.
    """
    return f"{SESSION_COOKIE}={value}"


def _sign_in(client: TestClient, caller: Caller) -> str:
    """
    Open a session for a caller, leaving the client's jar empty.

    :param client: Test client.
    :param caller: A caller who signs in.
    :returns: The session cookie value.
    """
    subject, roles = IDENTITIES[caller]
    cookie = sign_in(
        client,
        sub=subject,
        roles=roles,
        name=subject.title(),
        email=f"{subject}@example.com",
    )
    client.cookies.clear()
    return cookie


def _seed_a(provider: PostgresStoreProvider) -> None:
    """
    Give A's published record a candidate and a decision.

    :param provider: Store provider.
    """
    with provider.lock_registration("central") as store:
        seed(
            store,
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(A_PUB, title=A_CANDIDATE),
        )
        published = store.get_published(
            AdrId(A, A_PUB), visibility=Visibility.internal([A])
        )
        assert published is not None
        store.append_decision(
            new_decision(
                published.id,
                published.digest,
                actor_subject=A_REVIEWER,
                actor_display=A_REVIEWER_NAME,
                comment=A_COMMENT,
            )
        )


def _link_to_p(provider: PostgresStoreProvider) -> None:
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


def _skip_poll(*args: object) -> None:
    """
    Stand in for the background poll of a poll request.

    :param args: The arguments of the poll.
    """


@contextlib.contextmanager
def open_world(engine: Engine, directory: Path) -> Iterator[World]:
    """
    Build both apps over freshly stored rows and sign the callers in.

    :param engine: Migrated engine; its tables are emptied first.
    :param directory: An empty directory for the catalog files.
    :returns: The world, until the context ends.
    """
    with engine.begin() as connection:
        truncate_all(connection)
    root = directory / "root"
    root.mkdir()
    public = directory / "public.yaml"
    public.write_text(public_catalog(root), encoding="utf-8")
    private = directory / "private.yaml"
    private.write_text(public_catalog(root, public=False), encoding="utf-8")
    with (
        client_factory(build_test_settings(), public) as make_client,
        pytest.MonkeyPatch.context() as patch,
    ):
        patch.setattr(sources_router, "run_polls", _skip_poll)
        clients = {
            Catalog.PUBLIC: make_client(),
            Catalog.PRIVATE: make_client(config_file=str(private)),
        }
        provider = PostgresStoreProvider(engine)
        seed_access(provider)
        seed_open(provider)
        _seed_a(provider)
        _link_to_p(provider)
        cookies = {
            caller: _sign_in(clients[Catalog.PUBLIC], caller)
            for caller in IDENTITIES
        }
        yield World(clients, cookies)
