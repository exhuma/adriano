"""
Every route of the API, its class and what it answers each caller.

:data:`ROUTES` is the one table: each OpenAPI operation (method and
path template) has exactly one row, which gives its class
(:class:`RouteClass`, ADR 0028), the URLs the matrix calls and the
status each caller gets for each URL. A route that takes a namespace
or a record is called in P, A, B and an unknown namespace, in this
order (:data:`RECORDS`, :data:`SOURCE_IDS`, :data:`ENTRIES`,
:data:`JOB_IDS`); a list route is called without a filter, then
filtered to each of them.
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
    A_JOB,
    B_JOB,
    P_JOB,
    UNKNOWN_JOB,
    Caller,
    Request,
)
from tests.routers.conftest import record_path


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
    #: ``/me``: no guard, so every caller gets 200, even one who sees
    #: no namespace.
    WHO_AM_I = "who am I"


NOWHERE = "nowhere"

#: The record a route is called with in P, A, B and an unknown
#: namespace.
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
#: The index of the unknown namespace in :data:`RECORDS` and the other
#: per-namespace tuples.
NOWHERE_INDEX = 3
#: The poll job a route is called with in P, A, B and an unknown
#: namespace.
JOB_IDS: tuple[tuple[str, uuid.UUID], ...] = (
    (P, P_JOB),
    (A, A_JOB),
    (B, B_JOB),
    (NOWHERE, UNKNOWN_JOB),
)
#: The registration of each namespace, and an unknown one.
SOURCE_IDS = ("opensrc", "central", "remote", NOWHERE)
#: The Not indexed entry of each namespace, and an unknown location.
ENTRIES = (
    P_ENTRY,
    A_ENTRY,
    B_ENTRY,
    NotIndexedKey(NOWHERE, "platform", "doc/none.md", "local"),
)

RECORD = "/api/v1/ns/{namespace}/records/{adr_uuid}"
CANDIDATE = f"{RECORD}/candidates/{{ref}}"
DIFF = f"{RECORD}/diff"
DECISIONS = f"{RECORD}/decisions"
JOBS = "/api/v1/ns/{namespace}/sources/jobs"
JOB = f"{JOBS}/{{job_id}}"


@dataclass(frozen=True, slots=True)
class Statuses:
    """
    The statuses a route answers each caller, one per URL.

    Each field lists them in the order of the route's URLs, separated
    by spaces; a single status stands for every URL.

    :param anonymous: Without a session cookie.
    :param nobody: Signed in without a grant.
    :param reader_a: Signed in as the reader of A.
    :param admin: Signed in as the admin, who reads everything.
    """

    anonymous: str
    nobody: str
    reader_a: str
    admin: str

    def of(self, caller: Caller, count: int) -> tuple[int, ...]:
        """
        List a caller's statuses.

        :param caller: The caller.
        :param count: The number of URLs of the route.
        :returns: One status per URL.
        """
        text: str = getattr(self, caller.name.lower())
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
    Build a record route's URL in each namespace of :data:`RECORDS`.

    :param tail: What follows the record's path (``/diff``).
    :param ref: Candidate ref, for the candidate route.
    :returns: The URLs.
    """
    return tuple(
        f"{record_path(adr_uuid, ref, namespace)}{tail}"
        for namespace, adr_uuid in RECORDS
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


def _single(kind: RouteClass, method: str, path: str, **extra: Any) -> Route:
    """
    Build the row of a route that takes no namespace, called as is.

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
NAMESPACES = tuple(namespace for namespace, _ in RECORDS)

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
            *_filtered("/api/v1/records", "namespace", NAMESPACES),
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
            *(record_path(uuid_, namespace=ns) for ns, uuid_ in DRAFTS),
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
            record_path(P_PUB, "local", namespace=P),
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
    Route(
        "POST",
        JOBS,
        SESSION,
        tuple(JOBS.format(namespace=namespace) for namespace in NAMESPACES),
        Statuses("401", "404", "404 403 404 404", "202 202 202 404"),
        body={},
    ),
    Route(
        "GET",
        JOB,
        SESSION,
        tuple(
            JOB.format(namespace=namespace, job_id=job_id)
            for namespace, job_id in JOB_IDS
        ),
        Statuses("401", "403", "404 200 404 404", "200 200 200 404"),
    ),
    _single(
        SESSION,
        "GET",
        "/api/v1/sources/runners",
        expected=Statuses("401", "403", "200", "200"),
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
