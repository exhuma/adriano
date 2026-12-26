"""
The error handlers: bodies, and the sign-in hint of hidden objects.

A small app raises each kind of error, with and without the anonymous
mark that :func:`app.auth.deps.get_principal` sets.
"""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.errors import (
    SIGN_IN_HINT,
    NotFoundError,
    UnknownOrHiddenError,
    mark_anonymous,
    register_handlers,
)


def _app() -> FastAPI:
    """
    Build an app whose routes raise not-found errors.

    :returns: The app; ``?anonymous=true`` marks the request anonymous.
    """
    app = FastAPI()
    register_handlers(app)

    @app.get("/hidden")
    def hidden(request: Request, anonymous: bool = False) -> None:
        if anonymous:
            mark_anonymous(request)
        raise UnknownOrHiddenError("thing not found", code="thing_not_found")

    @app.get("/missing")
    def missing(request: Request, anonymous: bool = False) -> None:
        if anonymous:
            mark_anonymous(request)
        raise NotFoundError("no such snapshot", code="unknown_revision")

    return app


@pytest.fixture
def client() -> TestClient:
    """
    Build a client of the error app.

    :returns: The client.
    """
    return TestClient(_app())


def test_hidden_object_tells_anonymous_callers_to_sign_in(
    client: TestClient,
) -> None:
    """Ensure an anonymous caller's hidden-object 404 has the hint."""
    response = client.get("/hidden?anonymous=true")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "thing not found",
        "code": "thing_not_found",
        "hint": SIGN_IN_HINT,
    }


def test_hidden_object_body_is_unchanged_when_signed_in(
    client: TestClient,
) -> None:
    """Ensure a request without the mark gets the plain body."""
    response = client.get("/hidden")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "thing not found",
        "code": "thing_not_found",
    }


def test_other_not_found_errors_get_no_hint(client: TestClient) -> None:
    """Ensure only objects that may be hidden get the hint."""
    response = client.get("/missing?anonymous=true")

    assert response.status_code == 404
    assert "hint" not in response.json()
