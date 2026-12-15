"""
The access matrix: who reaches every route, and what they get back.

Every OpenAPI operation has one row in
:data:`~tests.routers.access_matrix.routes.ROUTES`, which gives its
class (anonymous read, session, push, auth/health or who am I; ADR
0028) and the status each caller gets in P (public), A and B (private)
and an unknown namespace. It is the only table of routes: a route
added without a row, or a row whose route is gone, fails
:func:`test_every_operation_is_classified` and
:func:`test_every_classified_route_exists`. The catalog, the callers
and the two apps are built once (:mod:`tests.routers.access_matrix.world`).

For every case the matrix checks the status, the cache headers of the
answers under ``/api/`` and ``/auth/`` (``/healthz`` and the schema keep
their own, :mod:`app.http_headers`), and that no body or header holds a
canary the caller may not see; a canary the request's own URL names may
come back in its 404. Hidden records answer byte for byte like unknown
ones, the job routes of a hidden namespace like those of an unknown
one, and only anonymous callers get the hint to sign in. With P
private, anonymous callers and callers without a grant see nothing:
the anonymous read routes refuse them, 401 and 403, while ``/me`` has
no guard and answers 200. Sign-in routes are exempt from the session
rule: they are how a caller gets a session.
"""

import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from httpx import Response
from sqlalchemy import Engine

from app.auth.csrf import UNSAFE_METHODS
from app.errors import SIGN_IN_HINT
from app.http_headers import PRIVATE_PREFIXES, is_below
from tests.routers.access.public.support import (
    P_ACTOR_DISPLAY,
    P_COMMENT,
    P_ENTRY,
    P_HIDDEN,
    P_PUB,
    P,
)
from tests.routers.access.support import (
    A_ERROR,
    A_PUB,
    B_COMMENT,
    B_PUB,
    B_REVIEWER,
    CANARY,
    UNKNOWN,
    B,
    entry_path,
    leaks,
    swapped,
)
from tests.routers.access_matrix.routes import (
    A_INDEX,
    CANDIDATE,
    CASES,
    DEV_ROLES,
    DIFF,
    DRAFTS,
    JOB,
    JOBS,
    NOWHERE_INDEX,
    RECORD,
    RECORDS,
    ROUTES,
    Case,
    Route,
    RouteClass,
)
from tests.routers.access_matrix.world import (
    A_REQUESTER,
    A_SECRETS,
    B_REQUESTER,
    CANARIES_FOR,
    P_REQUESTER,
    PLACEHOLDER_KEYS_FOR,
    Caller,
    Catalog,
    Request,
    World,
    open_world,
)
from tests.routers.conftest import record_path

#: The code of each refusal of a caller without a session or a grant.
REFUSALS = {401: "not_authenticated", 403: "permission_required"}
UNAUTHENTICATED = {401: "not_authenticated"}

#: Canaries that ``GET /auth/dev/roles`` shows on purpose: the route is
#: mounted with dev auth only, to list the roles of the sign-in presets.
DEV_ROLES_SHOWS = (
    '"test"',
    '"second"',
    "adr-reviewer",
)


@pytest.fixture(scope="module")
def world(
    migrated_engine: Engine, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[World]:
    """
    Build the catalog, the apps and the callers once for the module.

    :param migrated_engine: Session-wide migrated engine.
    :param tmp_path_factory: Pytest temporary directory factory.
    :returns: The world.
    """
    directory: Path = tmp_path_factory.mktemp("access-matrix")
    with open_world(migrated_engine, directory) as built:
        yield built


def _send(
    world: World, case: Case, catalog: Catalog = Catalog.PUBLIC
) -> Response:
    """
    Send a case's request as its caller.

    :param world: The world.
    :param case: The case.
    :param catalog: The app that answers.
    :returns: The response.
    """
    return world.send(case.caller, case.request, catalog)


def _outcome(
    response: Response, codes: Mapping[int, str]
) -> tuple[int, str | None]:
    """
    Read a response's status, and its code if *codes* names the status.

    :param response: The response.
    :param codes: The statuses whose code is checked.
    :returns: Status and code.
    """
    status = response.status_code
    return status, response.json()["code"] if status in codes else None


def _operations(world: World) -> set[tuple[str, str]]:
    """
    List the operations of the OpenAPI schema.

    :param world: The world.
    :returns: Method and path template of each.
    """
    schema = world.send(Caller.ANONYMOUS, Request("GET", "/openapi.json"))
    return {
        (method.upper(), template)
        for template, operations in schema.json()["paths"].items()
        for method in operations
    }


CLASSIFIED = {(route.method, route.template) for route in ROUTES}


def test_every_operation_is_classified(world: World) -> None:
    """Ensure a new route fails until ROUTES gives it a class."""
    assert sorted(_operations(world) - CLASSIFIED) == []


def test_every_classified_route_exists(world: World) -> None:
    """Ensure a route that no longer exists leaves ROUTES too."""
    assert sorted(CLASSIFIED - _operations(world)) == []


def test_each_route_has_one_row() -> None:
    """Ensure no operation has two classes, and each row is complete."""
    rows = [(route.method, route.template) for route in ROUTES]
    twice = sorted({row for row in rows if rows.count(row) > 1})
    ragged = [
        f"{caller} {route.method} {route.template}"
        for route in ROUTES
        for caller in Caller
        if len(route.expected.of(caller, len(route.urls))) != len(route.urls)
    ]

    assert (twice, ragged) == ([], [])


def _class_refusal(case: Case) -> int | None:
    """
    Read the status a route's class imposes on a caller.

    :param case: The case.
    :returns: 401 where the class refuses the caller, else ``None``.
    """
    route, anonymous = case.route, case.caller is Caller.ANONYMOUS
    if route.kind is RouteClass.PUSH:
        return 401
    if route.kind is RouteClass.AUTH_HEALTH or not anonymous:
        return None
    if route.kind is RouteClass.SESSION or route.method in UNSAFE_METHODS:
        return 401
    return None


def test_classes_fix_the_refusals() -> None:
    """Ensure the table refuses what each class must refuse."""
    wrong = [
        str(case)
        for case in CASES
        if _class_refusal(case) not in (None, case.expected)
    ]

    assert wrong == []


@pytest.mark.parametrize("case", CASES, ids=str)
def test_status(world: World, case: Case) -> None:
    """Ensure each caller gets the status the table pins."""
    response = _send(world, case)

    expected = (case.expected, UNAUTHENTICATED.get(case.expected))
    assert _outcome(response, UNAUTHENTICATED) == expected


def _tokens(response: Response, name: str) -> set[str]:
    """
    Collect the lower-cased tokens of a comma-separated header.

    :param response: The response.
    :param name: Header name.
    :returns: Its tokens.
    """
    return {
        token.strip().lower()
        for value in response.headers.get_list(name)
        for token in value.split(",")
    }


@pytest.mark.parametrize(
    "case",
    [
        case
        for case in CASES
        if is_below(urlsplit(case.request.url).path, PRIVATE_PREFIXES)
    ],
    ids=str,
)
def test_answers_are_never_cached(world: World, case: Case) -> None:
    """Ensure every answer says no-store and varies with the cookie."""
    response = _send(world, case)

    assert (
        "no-store" in _tokens(response, "cache-control"),
        "cookie" in _tokens(response, "vary"),
    ) == (True, True)


#: The cases of callers who must not see some canaries.
SCANNED = [case for case in CASES if CANARIES_FOR[case.caller]]


def _scanned_canaries(case: Case) -> tuple[str, ...]:
    """
    List the canaries a case's response must not hold.

    A canary the request's own URL names may come back in its 404. The
    dev sign-in presets exist to list the namespace ids and reviewer
    roles, and the route is mounted with dev auth only, so
    ``GET /auth/dev/roles`` is exempt from those canaries alone.

    :param case: The case.
    :returns: The canaries to look for.
    """
    exempt = DEV_ROLES_SHOWS if case.route.template == DEV_ROLES else ()
    return tuple(
        canary
        for canary in CANARIES_FOR[case.caller]
        if canary not in case.request.url and canary not in exempt
    )


@pytest.mark.parametrize("case", SCANNED, ids=str)
def test_no_canary_reaches_the_caller(world: World, case: Case) -> None:
    """Ensure no body or header holds a canary the caller may not see."""
    response = _send(world, case)

    allowed = PLACEHOLDER_KEYS_FOR[case.caller]
    assert leaks(response, _scanned_canaries(case), allowed) == []


#: Every answer the table expects to be a 404 of the API.
NOT_FOUND = [
    case
    for case in CASES
    if case.expected == 404 and case.request.url.startswith("/api/")
]


@pytest.mark.parametrize("case", NOT_FOUND, ids=str)
def test_only_anonymous_404s_say_to_sign_in(world: World, case: Case) -> None:
    """Ensure the sign-in hint goes to anonymous callers, and only them."""
    hint = _send(world, case).json().get("hint")

    assert hint == (SIGN_IN_HINT if case.caller is Caller.ANONYMOUS else None)


@pytest.mark.parametrize(
    "case",
    [c for c in NOT_FOUND if c.route.template in (RECORD, CANDIDATE, DIFF)],
    ids=str,
)
def test_hidden_404_is_an_unknown_404(world: World, case: Case) -> None:
    """Ensure a hidden record answers byte for byte like an unknown one."""
    namespace, adr_uuid = (*RECORDS, *DRAFTS)[case.index]
    unknown_url = case.route.urls[A_INDEX].replace(str(A_PUB), str(UNKNOWN))

    unknown = world.send(case.caller, Request("GET", unknown_url))

    expected = swapped(unknown, UNKNOWN, f"{namespace}:{adr_uuid}")
    assert _send(world, case).text == expected


@pytest.mark.parametrize(
    "case",
    [c for c in NOT_FOUND if c.route.template in (JOBS, JOB)],
    ids=str,
)
def test_hidden_namespace_404_is_an_unknown_404(
    world: World, case: Case
) -> None:
    """Ensure jobs of a hidden namespace answer like an unknown one's."""
    route = case.route
    unknown = Request(route.method, route.urls[NOWHERE_INDEX], route.body)

    expected = world.send(case.caller, unknown).text
    assert _send(world, case).text == expected


def _blind_status(case: Case) -> int:
    """
    Read the status of a caller who sees no namespace.

    :param case: A case of an anonymous caller or one without a grant.
    :returns: The refusal on the anonymous read routes; on the other
        routes, the status of the table.
    """
    if case.route.kind is RouteClass.ANONYMOUS_READ:
        return 401 if case.caller is Caller.ANONYMOUS else 403
    return case.expected


@pytest.mark.parametrize(
    "case",
    [c for c in CASES if c.caller in (Caller.ANONYMOUS, Caller.NOBODY)],
    ids=str,
)
def test_caller_who_sees_nothing(world: World, case: Case) -> None:
    """Ensure the read routes refuse callers who see no namespace."""
    response = _send(world, case, Catalog.PRIVATE)

    expected = _blind_status(case)
    assert _outcome(response, REFUSALS) == (expected, REFUSALS.get(expected))


def _bare(route: Route) -> Request:
    """
    Build a request without body or query, path parameters malformed.

    :param route: The route.
    :returns: The request.
    """
    return Request(route.method, re.sub(r"\{[^}]+\}", "x", route.template))


#: Routes that answer 401 without a session before anything else: all
#: but sign-in, health and ``/me``; the anonymous read routes only when
#: the caller sees no namespace.
NEED_SESSION = [
    route
    for route in ROUTES
    if route.kind not in (RouteClass.AUTH_HEALTH, RouteClass.WHO_AM_I)
]


@pytest.mark.parametrize(
    ("catalog", "route"),
    [
        pytest.param(
            catalog, route, id=f"{catalog} {route.method} {route.template}"
        )
        for catalog in Catalog
        for route in NEED_SESSION
        if catalog is Catalog.PRIVATE
        or route.kind is not RouteClass.ANONYMOUS_READ
    ],
)
def test_bare_requests_need_a_session(
    world: World, catalog: Catalog, route: Route
) -> None:
    """Ensure a request without a session is refused before validation."""
    response = world.send(Caller.ANONYMOUS, _bare(route), catalog)

    assert _outcome(response, REFUSALS) == (401, "not_authenticated")


#: Answers to the admin that hold canaries: proof that the scans can
#: find them.
CONTROLS = (
    ("/api/v1/sources", (P_HIDDEN, CANARY, A_ERROR)),
    ("/api/v1/sources/runners", (P_REQUESTER, A_REQUESTER, B_REQUESTER)),
    ("/api/v1/not-indexed?source_id=opensrc", (P_HIDDEN,)),
    (entry_path(P_ENTRY), (P_HIDDEN,)),
    (
        record_path(P_PUB, namespace=P),
        (P_ACTOR_DISPLAY, P_COMMENT, f"{P_HIDDEN} candidate"),
    ),
    (record_path(A_PUB), A_SECRETS),
    (record_path(B_PUB, namespace=B), (B_REVIEWER, B_COMMENT)),
)


@pytest.mark.parametrize(("url", "canaries"), CONTROLS)
def test_admin_sees_the_canaries(
    world: World, url: str, canaries: tuple[str, ...]
) -> None:
    """Ensure the canaries are in the answers to a reader (control)."""
    response = world.send(Caller.ADMIN, Request("GET", url))

    assert leaks(response, canaries) == list(canaries)
