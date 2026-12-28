"""
The access matrix: who reaches every route, and what they get back.

Every OpenAPI operation has one row in
:data:`~tests.routers.access_matrix.routes.ROUTES`, which gives its
class (anonymous read, session, push, auth/health or who am I; ADR
0028) and the status each caller gets in P (public), A and B (private)
and an unknown space. It is the only table of routes: a route
added without a row, or a row whose route is gone, fails
:func:`test_every_operation_is_classified` and
:func:`test_every_classified_route_exists`. The catalog, the callers
and the app are built once (:mod:`tests.routers.access_matrix.world`).

For every case the matrix checks the status, the cache headers of the
answers under ``/api/`` and ``/auth/`` (``/healthz`` and the schema keep
their own, :mod:`app.http_headers`), and that no body or header holds a
canary the caller may not see; a canary the request's own URL names may
come back in its 404. Hidden records answer byte for byte like unknown
ones, the routes that manage a hidden space like those of an unknown
one, and only anonymous callers get the hint to sign in. With P
private, anonymous callers and callers without a permission see nothing:
the anonymous read routes refuse them, 401 and 403, while ``/me`` and
the spaces have no guard. The routes below ``/auth`` are exempt from
the session rule: they are how a caller gets a session.
"""

import re
from collections.abc import Iterator, Mapping
from urllib.parse import urlsplit

import pytest
from httpx import Response
from sqlalchemy import Engine

from app.errors import SIGN_IN_HINT
from app.http_headers import PRIVATE_PREFIXES, is_below
from tests.auth_helpers import UNSAFE_METHODS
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
    ADMIN_ONLY,
    CANDIDATE,
    CASES,
    DIFF,
    DRAFTS,
    NOWHERE_INDEX,
    RECORD,
    RECORDS,
    ROUTES,
    SPACE,
    SPACES,
    Case,
    Route,
    RouteClass,
)
from tests.routers.access_matrix.world import (
    A_SECRETS,
    CANARIES_FOR,
    MANAGED,
    PLACEHOLDER_KEYS_FOR,
    Caller,
    Catalog,
    Request,
    World,
    open_world,
)
from tests.routers.conftest import record_path
from tests.support.catalog import source_id

#: The code of each refusal of a caller without a session or a grant.
UNAUTHENTICATED = {401: "unauthorized"}
REFUSALS = {**UNAUTHENTICATED, 403: "permission_required"}
#: The code of a push without a push token, a scheme of its own.
NO_PUSH_TOKEN = {401: "not_authenticated"}


@pytest.fixture(scope="module")
def world(migrated_engine: Engine) -> Iterator[World]:
    """
    Build the catalog, the app and the callers once for the module.

    :param migrated_engine: Session-wide migrated engine.
    :returns: The world.
    """
    with open_world(migrated_engine) as built:
        yield built


def _send(
    world: World, case: Case, catalog: Catalog = Catalog.PUBLIC
) -> Response:
    """
    Send a case's request as its caller.

    :param world: The world.
    :param case: The case.
    :param catalog: Whether P is public.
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


def _codes(route: Route) -> Mapping[int, str]:
    """
    Tell the code of a route's 401.

    :param route: The route.
    :returns: The code by status.
    """
    if route.kind is RouteClass.PUSH:
        return NO_PUSH_TOKEN
    return UNAUTHENTICATED


def _operations(world: World) -> set[tuple[str, str]]:
    """
    List the operations of the OpenAPI schema.

    :param world: The world.
    :returns: Method and path template of each.
    """
    schema = world.send(Caller.ANONYMOUS, Request("GET", "/openapi.json"))
    return {
        (method.upper(), _shape(template))
        for template, operations in schema.json()["paths"].items()
        for method in operations
    }


def _shape(template: str) -> str:
    """
    Drop the names of the path parameters of a template.

    :param template: The template.
    :returns: The template with ``{}`` for each parameter.
    """
    return re.sub(r"\{[^}]+\}", "{}", template)


CLASSIFIED = {(route.method, _shape(route.template)) for route in ROUTES}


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

    codes = _codes(case.route)
    expected = (case.expected, codes.get(case.expected))
    assert _outcome(response, codes) == expected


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

    A canary the request's own URL names may come back in its 404.

    :param case: The case.
    :returns: The canaries to look for.
    """
    return tuple(
        canary
        for canary in CANARIES_FOR[case.caller]
        if canary not in case.request.url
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
    space, adr_uuid = (*RECORDS, *DRAFTS)[case.index]
    unknown_url = case.route.urls[A_INDEX].replace(str(A_PUB), str(UNKNOWN))

    unknown = world.send(case.caller, Request("GET", unknown_url))

    expected = swapped(unknown, UNKNOWN, f"{space}:{adr_uuid}")
    assert _send(world, case).text == expected


@pytest.mark.parametrize(
    "case",
    [
        case
        for case in NOT_FOUND
        if case.route.template.startswith(SPACE)
        and not case.route.template.startswith(RECORD)
        and case.caller is not Caller.MANAGER
    ],
    ids=str,
)
def test_hidden_space_404_is_an_unknown_404(world: World, case: Case) -> None:
    """Ensure managing a hidden space answers like an unknown one."""
    route = case.route
    unknown = Request(route.method, route.urls[NOWHERE_INDEX], route.body)

    space = SPACES[case.index]
    expected = world.send(case.caller, unknown).text
    assert _send(world, case).text.replace(f"'{space}'", "'nowhere'") == (
        expected
    )


def _blind_status(case: Case) -> int:
    """
    Read the status of a caller who sees no space.

    :param case: A case of an anonymous caller or one without a grant.
    :returns: The refusal on the anonymous read routes; on the other
        routes, the status of the table.
    """
    if case.route.kind is RouteClass.ANONYMOUS_READ:
        return 401 if case.caller is Caller.ANONYMOUS else 403
    if case.route.template == SPACE and case.route.method == "GET":
        return 404
    return case.expected


@pytest.mark.parametrize(
    "case",
    [
        case
        for case in CASES
        if case.caller not in (Caller.READER_A, Caller.MANAGER)
    ],
    ids=str,
)
def test_caller_who_sees_nothing(world: World, case: Case) -> None:
    """Ensure the read routes refuse callers who see no space."""
    response = _send(world, case, Catalog.PRIVATE)

    expected = _blind_status(case)
    codes = REFUSALS | _codes(case.route)
    if case.route.template in ADMIN_ONLY:
        codes[403] = "forbidden"
    assert _outcome(response, codes) == (expected, codes.get(expected))


def _bare(route: Route) -> Request:
    """
    Build a request without body or query, path parameters malformed.

    :param route: The route.
    :returns: The request.
    """
    return Request(route.method, re.sub(r"\{[^}]+\}", "x", route.template))


#: Routes that answer 401 without a session before anything else: all
#: but sign-in, health and ``/me``; the anonymous read routes only when
#: the caller sees no space.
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

    codes = _codes(route)
    assert _outcome(response, codes) == (401, codes[401])


#: Answers to the manager that hold canaries: proof that the scans can
#: find them.
CONTROLS = (
    ("/api/v1/sources", (P_HIDDEN, CANARY, A_ERROR)),
    *(
        (f"/api/v1/spaces/{space}/{what}", (canary,))
        for space, (source, canary) in MANAGED.items()
        for what in (
            "runners",
            "invitations",
            f"sources/{source_id(source)}/push-tokens",
        )
    ),
    (f"/api/v1/not-indexed?source_id={source_id('opensrc')}", (P_HIDDEN,)),
    (entry_path(P_ENTRY), (P_HIDDEN,)),
    (
        record_path(P_PUB, space=P),
        (P_ACTOR_DISPLAY, P_COMMENT, f"{P_HIDDEN} candidate"),
    ),
    (record_path(A_PUB), A_SECRETS),
    (record_path(B_PUB, space=B), (B_REVIEWER, B_COMMENT)),
)


@pytest.mark.parametrize(("url", "canaries"), CONTROLS)
def test_manager_sees_the_canaries(
    world: World, url: str, canaries: tuple[str, ...]
) -> None:
    """Ensure the canaries are in the answers to a reader (control)."""
    response = world.send(Caller.MANAGER, Request("GET", url))

    assert leaks(response, canaries) == list(canaries)
