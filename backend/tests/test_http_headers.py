"""
Tests for the cache headers of the API and sign-in responses.

The middleware is checked on a small Starlette app (header merging,
streamed bodies, other paths) and on the real application (success
and error answers under ``/api/`` and ``/auth/``).
"""

from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient
from httpx import Response as HttpResponse
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response, StreamingResponse
from starlette.routing import Route

from app.http_headers import CacheHeadersMiddleware, is_below

#: Headers a route of the small app sets itself.
OWN = {"Cache-Control": "max-age=60", "Vary": "Accept-Encoding"}


async def _plain(request: Request) -> Response:
    """
    Answer with the headers the request names in its query.

    :param request: The request (``?vary=`` overrides the Vary value).
    :returns: The response.
    """
    vary = request.query_params.get("vary", OWN["Vary"])
    return PlainTextResponse("plain", headers={**OWN, "Vary": vary})


async def _chunks() -> AsyncIterator[bytes]:
    """
    Produce a streamed body in three chunks.

    :returns: The chunks.
    """
    for chunk in (b"one ", b"two ", b"three"):
        yield chunk


async def _streamed(_request: Request) -> Response:
    """
    Answer with a streamed body.

    :param _request: The request (unused).
    :returns: The response.
    """
    return StreamingResponse(_chunks(), media_type="text/plain")


@pytest.fixture
def small() -> TestClient:
    """
    Wrap a small app with the middleware.

    :returns: Its client.
    """
    app = Starlette(
        routes=[
            Route("/api/plain", _plain),
            Route("/api/stream", _streamed),
            Route("/auth/plain", _plain),
            Route("/elsewhere", _plain),
        ]
    )
    return TestClient(CacheHeadersMiddleware(app))


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/api", True),
        ("/api/v1/me", True),
        ("/auth/session", True),
        ("/apiary", False),
        ("/healthz", False),
        ("/", False),
    ],
)
def test_is_below_matches_whole_segments(path: str, expected: bool) -> None:
    """Ensure a prefix matches itself and paths below it, nothing else."""
    assert is_below(path, ("/api", "/auth")) is expected


@pytest.mark.parametrize("path", ["/api/plain", "/auth/plain"])
def test_private_answer_is_never_stored(small: TestClient, path: str) -> None:
    """Ensure no-store replaces the route's value and who asks joins Vary."""
    response = small.get(path)

    assert response.headers.get_list("cache-control") == ["no-store"]
    assert response.headers.get_list("vary") == [
        "Accept-Encoding, Cookie, Authorization"
    ]


def test_nothing_is_added_twice_to_vary(small: TestClient) -> None:
    """Ensure a Vary that names both already stays as it is."""
    response = small.get("/api/plain", params={"vary": "cookie, authorization"})

    assert response.headers.get_list("vary") == ["cookie, authorization"]


def test_streamed_body_passes_through(small: TestClient) -> None:
    """Ensure a streamed answer keeps its body and gets the headers."""
    response = small.get("/api/stream")

    assert response.text == "one two three"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["vary"] == "Cookie, Authorization"


def test_other_paths_keep_their_headers(small: TestClient) -> None:
    """Ensure answers outside /api and /auth are left alone."""
    response = small.get("/elsewhere")

    assert response.headers["cache-control"] == OWN["Cache-Control"]
    assert response.headers["vary"] == OWN["Vary"]


def _assert_private(response: HttpResponse) -> None:
    """
    Check the cache headers of an answer under /api or /auth.

    :param response: The response.
    """
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["vary"] == "Cookie, Authorization"


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/api/v1/me", 200),
        ("GET", "/auth/session", 200),
        ("GET", "/auth/landing.js", 200),
        ("GET", "/api/v1/sources", 401),
        ("POST", "/api/v1/spaces/test/sources/jobs", 401),
        ("GET", "/api/v1/nothing-here", 404),
        ("DELETE", "/api/v1/me", 405),
        ("GET", "/auth/login", 503),
    ],
)
def test_api_and_auth_answers_are_never_stored(
    client: TestClient, method: str, path: str, status: int
) -> None:
    """Ensure success and error answers carry the cache headers."""
    response = client.request(method, path, follow_redirects=False)

    assert response.status_code == status
    _assert_private(response)


def test_health_keeps_its_headers(client: TestClient) -> None:
    """Ensure /healthz is outside the private prefixes."""
    response = client.get("/healthz")

    assert "cache-control" not in response.headers
    assert "vary" not in response.headers
