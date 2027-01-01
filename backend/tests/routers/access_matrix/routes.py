"""
Every route of the API, its class and what it answers each caller.

:data:`ROUTES` is the one table: each OpenAPI operation (method and
path template) has exactly one row, which gives its class
(:class:`RouteClass`, ADR 0028), the URLs the matrix calls and the
status each caller gets for each URL. A route that takes a space
or a record is called in P, A, B and an unknown space, in this
order (:data:`RECORDS`, :data:`SOURCE_IDS`, :data:`ENTRIES`); a list route
is called without a filter, then filtered to each of them.
:data:`CASES` crosses the rows with the callers.
"""

import enum
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.storage.port import NotIndexedKey
from tests.routers.access.public.support import (
    P_DRAFT,
    P_ENTRY,
    P_HIDDEN,
    P_PUB,
    P,
)
from tests.routers.access.support import (
    A_ENTRY,
    A_PUB,
    B_DRAFT,
    B_ENTRY,
    B_PUB,
    CANARY,
    UNKNOWN,
    A,
    B,
    entry_path,
)
from tests.routers.access_matrix.world import (
    Caller,
    Request,
)
from tests.routers.conftest import record_path
from tests.support.catalog import source_id


class RouteClass(enum.StrEnum):
    """Who may reach a route (ADR 0028)."""

    #: Answers at the caller's visibility, anonymous callers included.
    ANONYMOUS_READ = "anonymous read"
    #: Needs a session: 401 for an anonymous caller, before anything.
    SESSION = "session"
    #: Needs a CI push token; a session is never accepted.
    PUSH = "push"
    #: Health, schema, sign-in and the caller's own agent tokens: no
    #: route of the catalog.
    AUTH_HEALTH = "auth/health"
    #: ``/me`` and the spaces: no guard, so every caller gets an answer,
    #: even one who sees no space.
    WHO_AM_I = "who am I"


NOWHERE = "nowhere"

#: The record a route is called with in P, A, B and an unknown
#: space.
RECORDS: tuple[tuple[str, uuid.UUID], ...] = (
    (P, P_PUB),
    (A, A_PUB),
    (B, B_PUB),
    (NOWHERE, UNKNOWN),
)
#: Draft records, called by the record route after :data:`RECORDS`:
#: only an admin (a full reader) sees them.
DRAFTS: tuple[tuple[str, uuid.UUID], ...] = ((B, B_DRAFT), (P, P_DRAFT))
#: The index of A in :data:`RECORDS`, where the unknown record of the
#: byte-identical 404 checks lives.
A_INDEX = 1
#: The index of the unknown space in :data:`RECORDS` and the other
#: per-space tuples.
NOWHERE_INDEX = 3
#: The source of each space, and an unknown one.
SOURCE_IDS = tuple(
    str(source_id(name)) for name in ("opensrc", "central", "remote", NOWHERE)
)
#: The Not indexed entry of each space, and an unknown location.
ENTRIES = (
    P_ENTRY,
    A_ENTRY,
    B_ENTRY,
    NotIndexedKey(source_id(NOWHERE), "platform", "doc/none.md", "local"),
)

RECORD = "/api/v1/spaces/{space}/records/{adr_uuid}"
CANDIDATE = f"{RECORD}/candidates/{{ref}}"
DIFF = f"{RECORD}/diff"
DECISIONS = f"{RECORD}/decisions"
SPACE = "/api/v1/spaces/{space}"
#: What only an admin may do.
ADMIN_ONLY = (
    f"{SPACE}/managers",
    "/api/v1/runners",
    "/api/v1/runners/{id}",
)


@dataclass(frozen=True, slots=True)
class Statuses:
    """
    The statuses a route answers each caller, one per URL.

    Each field lists them in the order of the route's URLs, separated
    by spaces; a single status stands for every URL.

    :param anonymous: Without a session cookie.
    :param nobody: Signed in without a permission.
    :param reader_a: Signed in as the reader of A.
    :param manager: Signed in as the manager of every space.
    :param admin: Signed in as the admin; default: like ``nobody``, since
        admins hold no permission in any space.
    """

    anonymous: str
    nobody: str
    reader_a: str
    manager: str
    admin: str = ""

    def of(self, caller: Caller, count: int) -> tuple[int, ...]:
        """
        List a caller's statuses.

        :param caller: The caller.
        :param count: The number of URLs of the route.
        :returns: One status per URL.
        """
        text: str = getattr(self, caller.name.lower()) or self.nobody
        codes = tuple(int(code) for code in text.split())
        return codes * count if len(codes) == 1 else codes


def every(status: int) -> Statuses:
    """
    Expect the same status for every caller and URL.

    :param status: The status.
    :returns: The statuses.
    """
    return Statuses(*[str(status)] * 4)


@dataclass(frozen=True, slots=True)
class Route:
    """
    One OpenAPI operation, its class and what the matrix expects.

    :param method: HTTP method.
    :param template: OpenAPI path template.
    :param kind: Its class.
    :param urls: The URLs the matrix calls.
    :param expected: The status of each caller for each URL.
    :param body: JSON body of the requests.
    :param signs_out: Whether a request ends its session.
    """

    method: str
    template: str
    kind: RouteClass
    urls: tuple[str, ...]
    expected: Statuses
    body: Mapping[str, Any] | None = None
    signs_out: bool = False


def _records(tail: str = "", ref: str | None = None) -> tuple[str, ...]:
    """
    Build a record route's URL in each space of :data:`RECORDS`.

    :param tail: What follows the record's path (``/diff``).
    :param ref: Candidate ref, for the candidate route.
    :returns: The URLs.
    """
    return tuple(
        f"{record_path(adr_uuid, ref, space)}{tail}"
        for space, adr_uuid in RECORDS
    )


def _filtered(path: str, name: str, values: tuple[str, ...]) -> tuple[str, ...]:
    """
    Build a list route's URL unfiltered, then filtered to each value.

    :param path: The route's path.
    :param name: The filter's query parameter.
    :param values: The filter values.
    :returns: The URLs.
    """
    return (path, *(f"{path}?{name}={value}" for value in values))


def _managed(
    method: str, tail: str, manager: str, *, reader: int = 403, **body: Any
) -> Route:
    """
    Build the row of a route that only the managers of a space may use.

    It answers 404 in a space where the caller holds no permission, also
    a public one, and 403 to its readers. The requests change nothing
    the other tests see: their ids are unknown, or a value is wrong.

    :param method: HTTP method.
    :param tail: What follows the path of the space.
    :param manager: The statuses of the manager.
    :param reader: The status of the reader of A, in A.
    :param body: JSON body of the requests.
    :returns: The row.
    """
    template, _, query = f"{SPACE}{tail}".partition("?")
    template = template.replace(str(UNKNOWN), "{id}")
    return Route(
        method,
        template,
        SESSION,
        tuple(f"{SPACE.format(space=space)}{tail}" for space in SPACES),
        Statuses("401", "404", f"404 {reader} 404 404", manager),
        body=body or None,
    )


def _single(kind: RouteClass, method: str, path: str, **extra: Any) -> Route:
    """
    Build the row of a route that takes no space, called as is.

    :param kind: Its class.
    :param method: HTTP method.
    :param path: Its path, which is also its template.
    :param extra: ``expected`` and the other :class:`Route` fields.
    :returns: The row.
    """
    return Route(method, path, kind, (path,), **extra)


ANON, SESSION = RouteClass.ANONYMOUS_READ, RouteClass.SESSION
AUTH, PUSH = RouteClass.AUTH_HEALTH, RouteClass.PUSH
WHO_AM_I = RouteClass.WHO_AM_I
OWN_TOKENS = Statuses("401", "200", "200", "200")
SPACES = tuple(space for space, _ in RECORDS)

TOKEN = "/auth/tokens/{token_id}"

#: Every OpenAPI operation. ``/auth/login`` answers 503 because the
#: provider of the tests does not exist, and the callback 400 because
#: nobody started a sign-in. The token routes are about the caller's
#: own tokens, so they need a session but no grant.
ROUTES: tuple[Route, ...] = (
    _single(AUTH, "GET", "/healthz", expected=every(200)),
    _single(AUTH, "GET", "/auth/login", expected=every(503)),
    _single(AUTH, "GET", "/auth/callback", expected=every(400)),
    _single(AUTH, "GET", "/auth/landing.js", expected=every(200)),
    _single(AUTH, "GET", "/auth/session", expected=every(200)),
    _single(AUTH, "POST", "/auth/logout", expected=every(200), signs_out=True),
    _single(AUTH, "GET", "/auth/tokens", expected=OWN_TOKENS),
    _single(
        AUTH,
        "POST",
        "/auth/tokens",
        body={"name": " "},
        expected=Statuses("401", "422", "422", "422"),
    ),
    Route(
        "DELETE",
        TOKEN,
        AUTH,
        (TOKEN.format(token_id=UNKNOWN),),
        Statuses("401", "404", "404", "404"),
    ),
    _single(WHO_AM_I, "GET", "/api/v1/me", expected=every(200)),
    Route(
        "GET",
        "/api/v1/records",
        ANON,
        (
            *_filtered("/api/v1/records", "space", SPACES),
            *(
                f"/api/v1/records?q={text}"
                for text in (B_PUB, CANARY, "Alpha", P_HIDDEN)
            ),
        ),
        every(200),
    ),
    _single(ANON, "GET", "/api/v1/facets", expected=every(200)),
    Route(
        "GET",
        RECORD,
        ANON,
        (
            *_records(),
            *(record_path(uuid_, space=ns) for ns, uuid_ in DRAFTS),
        ),
        Statuses(
            "200 404 404 404 404 404",
            "200 404 404 404 404 404",
            "200 200 404 404 404 404",
            "200 200 200 404 200 200",
        ),
    ),
    Route(
        "GET",
        CANDIDATE,
        ANON,
        (
            *_records(ref="feature"),
            record_path(P_PUB, "local", space=P),
        ),
        Statuses(
            "404 404 404 404 200",
            "404 404 404 404 200",
            "404 200 404 404 200",
            "200 200 200 404 200",
        ),
    ),
    Route(
        "GET",
        DIFF,
        ANON,
        _records("/diff"),
        Statuses(
            "401", "403 404 404 404", "403 200 404 404", "200 200 200 404"
        ),
    ),
    _single(
        SESSION,
        "GET",
        "/api/v1/sources",
        expected=Statuses("401", "403", "200", "200"),
    ),
    _single(WHO_AM_I, "GET", "/api/v1/spaces", expected=every(200)),
    Route(
        "GET",
        SPACE,
        WHO_AM_I,
        tuple(SPACE.format(space=space) for space in SPACES),
        Statuses(
            "200 404 404 404",
            "200 404 404 404",
            "200 200 404 404",
            "200 200 200 404",
        ),
    ),
    _single(
        SESSION,
        "POST",
        "/api/v1/spaces",
        body={"slug": "Not A Slug", "name": "x"},
        expected=Statuses("401", "422", "422", "422"),
    ),
    # A blank name is refused only after the permission was checked.
    _managed(
        "PUT",
        "",
        "422 422 422 404",
        name=" ",
        description="",
        accepts_shared_runners=True,
        visibility="members",
        approval_required=True,
        allow_self_approval=False,
    ),
    # Each space holds a verdict, so it can't be deleted.
    _managed("DELETE", "", "409 409 409 404"),
    _managed("GET", "/members", "200 200 200 404", reader=200),
    _managed(
        "PUT", f"/members/{UNKNOWN}", "404 404 404 404", permissions=["read"]
    ),
    _managed("DELETE", f"/members/{UNKNOWN}", "204 204 204 404"),
    _managed("GET", "/roles", "200 200 200 404", reader=200),
    # Only a manager who is an admin links roles: see test_management.py.
    _managed(
        "PUT", "/roles", "403 403 403 404", role="unused", permissions=["read"]
    ),
    _managed("DELETE", "/roles?role=unused", "403 403 403 404"),
    _managed("GET", "/invitations", "200 200 200 404"),
    _managed(
        "POST",
        "/invitations",
        "422 422 422 404",
        permissions=["read"],
        note="x" * 201,
    ),
    _managed("DELETE", f"/invitations/{UNKNOWN}", "204 204 204 404"),
    _managed("GET", "/sources", "200 200 200 404"),
    _managed(
        "POST",
        "/sources",
        "422 422 422 404",
        name=" ",
        adapter="folder",
        settings={"folder": "adrs"},
    ),
    _managed("PUT", "/sources/order", "422 422 422 404", order=[]),
    _managed(
        "PUT",
        f"/sources/{UNKNOWN}",
        "404 404 404 404",
        name="x",
        settings={"folder": "adrs"},
    ),
    _managed("DELETE", f"/sources/{UNKNOWN}", "404 404 404 404"),
    _managed("POST", f"/sources/{UNKNOWN}/sync", "404 404 404 404"),
    _managed("GET", f"/sources/{UNKNOWN}/push-tokens", "404 404 404 404"),
    _managed(
        "POST", f"/sources/{UNKNOWN}/push-tokens", "404 404 404 404", name="x"
    ),
    _managed(
        "DELETE",
        f"/sources/{UNKNOWN}/push-tokens/{UNKNOWN}",
        "404 404 404 404",
    ),
    _managed("GET", "/runners", "200 200 200 404"),
    _managed("POST", "/runners", "422 422 422 404", name=" "),
    _managed("DELETE", f"/runners/{UNKNOWN}", "204 204 204 404"),
    Route(
        "POST",
        f"{SPACE}/managers",
        SESSION,
        tuple(f"{SPACE.format(space=space)}/managers" for space in SPACES),
        Statuses("401", "403", "403", "403", "204 204 204 404"),
        body={"user_id": "x", "display_name": "X"},
    ),
    *(
        _single(
            SESSION,
            "POST",
            f"/api/v1/invitations/{action}",
            body={"token": "unknown"},
            expected=Statuses("401", "404", "404", "404"),
        )
        for action in ("lookup", "accept")
    ),
    _single(
        SESSION,
        "GET",
        "/api/v1/runners",
        expected=Statuses("401", "403", "403", "403", "200"),
    ),
    _single(
        SESSION,
        "POST",
        "/api/v1/runners",
        body={"name": " "},
        expected=Statuses("401", "403", "403", "403", "422"),
    ),
    Route(
        "DELETE",
        "/api/v1/runners/{id}",
        SESSION,
        (f"/api/v1/runners/{UNKNOWN}",),
        Statuses("401", "403", "403", "403", "204"),
    ),
    Route(
        "GET",
        "/api/v1/not-indexed",
        SESSION,
        _filtered("/api/v1/not-indexed", "source_id", SOURCE_IDS),
        Statuses("401", "403", "200", "200"),
    ),
    Route(
        "GET",
        "/api/v1/not-indexed/entry",
        SESSION,
        tuple(entry_path(key) for key in ENTRIES),
        Statuses("401", "403", "404 200 404 404", "200 200 200 404"),
    ),
    Route(
        "POST",
        DECISIONS,
        SESSION,
        _records("/decisions"),
        Statuses("401", "403", "404 403 404 404", "403 403 403 404"),
        body={"action": "accepted"},
    ),
    _single(PUSH, "PUT", "/api/v1/candidates", expected=every(401)),
    _single(PUSH, "POST", "/api/v1/candidates", expected=every(401)),
)


@dataclass(frozen=True, slots=True)
class Case:
    """
    One caller calling one URL of a route.

    :param route: The route.
    :param caller: The caller.
    :param index: The URL's index in :attr:`Route.urls`.
    """

    route: Route
    caller: Caller
    index: int

    @property
    def request(self) -> Request:
        """
        Build the request.

        :returns: The request.
        """
        route = self.route
        return Request(
            route.method, route.urls[self.index], route.body, route.signs_out
        )

    @property
    def expected(self) -> int:
        """
        Read the status the table expects.

        :returns: The status.
        """
        route = self.route
        return route.expected.of(self.caller, len(route.urls))[self.index]

    def __str__(self) -> str:
        """
        Name the case for test ids.

        :returns: Caller, method and URL.
        """
        return f"{self.caller} {self.route.method} {self.request.url}"


#: Every caller calling every URL of every route.
CASES = tuple(
    Case(route, caller, index)
    for route in ROUTES
    for caller in Caller
    for index in range(len(route.urls))
)
