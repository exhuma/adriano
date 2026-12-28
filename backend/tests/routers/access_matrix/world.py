"""
The catalog and the callers of the access matrix, built once.

The database holds the spaces P (public), A and B of
:mod:`tests.routers.access.public.support`. With
:attr:`Catalog.PRIVATE`, a request finds P without public access, so that
anonymous callers and callers without a permission see nothing.

Each of P, A and B holds a published ADR, a candidate of it and a
decision with a reviewer, a display name and a comment: the rows of
:func:`~tests.routers.access.support.seed_access` and
:func:`~tests.routers.access.public.support.seed_open`, plus A's
candidate and decision (:data:`A_SECRETS`). A record of B updates P's
and one of A obsoletes it
(:func:`~tests.routers.access.public.support.link_to_p`), so P's
record shows placeholders for linkers the published level must not
name.

What only the managers of a space may see also carries a canary: the
problems of its failed sync, and the name of its runner, of the push
token of its source and of an invitation (:data:`MANAGED`).
:data:`CANARIES_FOR` lists what each caller must never get, and
:data:`PLACEHOLDER_KEYS_FOR` where a placeholder may still name a
space the caller cannot read.

The callers sign in once; :meth:`World.send` sends their session
cookie and remembers every answer, so each request of the matrix is
sent once whatever the number of tests that check it.
"""

import contextlib
import datetime
import enum
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from purveyor.runners.models import Runner
from purveyor.spaces.models import Invitation
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.domain.identity import AdrId
from app.storage.port import RecordState
from app.storage.postgres.models import PushTokenRow
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import SESSION_COOKIE, client_factory, sign_in
from tests.conftest import build_test_settings
from tests.routers.access.public.support import (
    B_TO_P,
    P_HIDDEN,
    PRIVATE,
    PUBLISHED_LEVEL,
    SPACE_P,
    P,
    link_to_p,
    seed_open,
)
from tests.routers.access.support import (
    A_ERROR,
    A_PUB,
    CANARIES,
    CANARY,
    PLACEHOLDER_KEYS,
    PUBLISHED_PLACEHOLDER_KEYS,
    SPACE_A,
    SPACE_B,
    A,
    B,
    accept_published,
    seed_access,
)
from tests.routers.conftest import adr, seed
from tests.storage.conftest import truncate_all
from tests.support.catalog import add_spaces, set_policy, source_id, space_id

#: Who decided A's record and why, and the title of its candidate:
#: hidden from every caller who cannot read A.
A_REVIEWER = "ALPHA-REVIEWER"
A_REVIEWER_NAME = "ALPHA-REVIEWER-NAME"
A_COMMENT = "ALPHA-COMMENT"
A_CANDIDATE = "ALPHA-CANDIDATE"
A_SECRETS = (A_REVIEWER, A_REVIEWER_NAME, A_COMMENT, A_CANDIDATE)

#: What only the managers of A may see.
A_MANAGED = "ALPHA-MANAGED"
#: Source and canary of what the managers of each space see. That of A is
#: hidden from its readers, too.
MANAGED = {
    P: ("opensrc", f"{P_HIDDEN}-MANAGED"),
    A: ("central", A_MANAGED),
    B: ("remote", f"{CANARY}-MANAGED"),
}


class Caller(enum.StrEnum):
    """The callers of the matrix."""

    ANONYMOUS = "anonymous"
    NOBODY = "nobody"
    READER_A = "reader-a"
    MANAGER = "manager"
    #: Runs the instance, and holds no permission in any space.
    ADMIN = "admin"


class Catalog(enum.StrEnum):
    """P is public, or P is private."""

    PUBLIC = "public"
    PRIVATE = "private"


#: Subject and roles of each caller who signs in.
IDENTITIES: Mapping[Caller, tuple[str, tuple[str, ...]]] = {
    Caller.NOBODY: ("nobody", ("nobody",)),
    Caller.READER_A: ("reader", ("reader-a",)),
    Caller.MANAGER: ("manager", ("manager",)),
    Caller.ADMIN: ("admin", ("instance-admin",)),
}

_PUBLISHED_ONLY = (*PRIVATE, *A_SECRETS, A_MANAGED)

#: What each caller must never get. Callers without a permission,
#: anonymous ones and the admin included, see P at the published level
#: only; the reader of A sees A fully and P at the published level (the
#: mixed case); the manager sees everything.
CANARIES_FOR: Mapping[Caller, tuple[str, ...]] = {
    Caller.ANONYMOUS: _PUBLISHED_ONLY,
    Caller.NOBODY: _PUBLISHED_ONLY,
    Caller.READER_A: (
        *CANARIES,
        *PUBLISHED_LEVEL,
        str(B_TO_P),
        A_ERROR,
        A_MANAGED,
    ),
    Caller.MANAGER: (),
    Caller.ADMIN: _PUBLISHED_ONLY,
}

#: The keys of a placeholder that may name a space the caller
#: cannot read. Callers without a permission see P at the published
#: level: only an outbound link's target space, which P's document names.
#: The reader of A is also a reader of the space it views A's records in.
PLACEHOLDER_KEYS_FOR: Mapping[Caller, frozenset[str]] = {
    Caller.ANONYMOUS: PUBLISHED_PLACEHOLDER_KEYS,
    Caller.NOBODY: PUBLISHED_PLACEHOLDER_KEYS,
    Caller.READER_A: PLACEHOLDER_KEYS,
    Caller.MANAGER: PLACEHOLDER_KEYS,
    Caller.ADMIN: PUBLISHED_PLACEHOLDER_KEYS,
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
    The app, the callers' sessions and the answers sent so far.

    :param client: A client of the app; its cookie jar stays empty.
    :param engine: Engine of the test database.
    :param cookies: The session cookie of each caller who signs in.
    :param answers: The answer of each request already sent.
    """

    client: TestClient
    engine: Engine
    cookies: Mapping[Caller, str]
    answers: dict[tuple[Catalog, Caller, str, str], Response] = field(
        default_factory=dict
    )
    _catalog: Catalog = Catalog.PUBLIC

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
        :param catalog: Whether P is public.
        :returns: The response.
        """
        key = (catalog, caller, request.method, request.url)
        if key not in self.answers:
            if catalog is not self._catalog:
                public = catalog is Catalog.PUBLIC
                set_policy(
                    self.engine, P, visibility="public" if public else "members"
                )
                self._catalog = catalog
            self.answers[key] = self._send(caller, request)
        return self.answers[key]

    def _send(self, caller: Caller, request: Request) -> Response:
        """
        Send a request with the caller's session cookie, if any.

        :param caller: Who sends it.
        :param request: The request.
        :returns: The response.
        """
        client = self.client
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
    with provider.unit_of_work() as store:
        seed(
            store,
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(A_PUB, title=A_CANDIDATE),
        )
        accept_published(
            store,
            AdrId(A, A_PUB),
            actor_id=A_REVIEWER,
            actor_display=A_REVIEWER_NAME,
            comment=A_COMMENT,
        )


def _seed_managed(engine: Engine) -> None:
    """
    Store a runner, a push token and an invitation in P, A and B.

    :param engine: Engine of the test database.
    """
    now = datetime.datetime.now(datetime.UTC)
    with Session(engine) as session, session.begin():
        for slug, (source, canary) in MANAGED.items():
            session.add_all(
                (
                    Runner(
                        space_id=space_id(slug),
                        name=canary,
                        token_hash=f"runner-{slug}",
                        created_at=now,
                    ),
                    PushTokenRow(
                        source_id=source_id(source),
                        name=canary,
                        token_hash=f"push-{slug}",
                        created_by="tests",
                    ),
                    Invitation(
                        space_id=space_id(slug),
                        token_hash=f"invitation-{slug}",
                        note=canary,
                        permissions=["read"],
                        created_by="tests",
                        expires_at=now + datetime.timedelta(days=1),
                    ),
                )
            )


@contextlib.contextmanager
def open_world(engine: Engine) -> Iterator[World]:
    """
    Build the app over freshly stored rows and sign the callers in.

    :param engine: Migrated engine; its tables are emptied first.
    :returns: The world, until the context ends.
    """
    with engine.begin() as connection:
        truncate_all(connection)
    add_spaces(engine, SPACE_P, SPACE_A, SPACE_B)
    provider = PostgresStoreProvider(sessionmaker(engine))
    seed_access(provider)
    seed_open(provider)
    _seed_a(provider)
    link_to_p(provider)
    _seed_managed(engine)
    settings = build_test_settings().model_copy(
        update={"oidc_admin_roles": frozenset({"instance-admin"})}
    )
    with client_factory(settings) as make_client:
        client = make_client()
        cookies = {caller: _sign_in(client, caller) for caller in IDENTITIES}
        yield World(client, engine, cookies)
