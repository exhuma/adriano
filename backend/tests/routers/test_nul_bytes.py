"""
Tests for the refusal of NUL characters in the path and query.

Each request would reach PostgreSQL, which cannot store a NUL, through
a different parameter: the search text and filters, a candidate ref
and the namespace segment of a record's path. The middleware
(:mod:`app.nul_bytes`) answers them all 422 ``invalid_parameter``
before any route, with the cache headers of the API, and leaves a
request without a NUL alone.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.routers.conftest import record_path

ADR_UUID = uuid.UUID("e0e0e0e0-0000-4000-8000-000000000001")

#: A request with a NUL character in each parameter that reaches the
#: database.
WITH_NUL = {
    "search-text": "/api/v1/records?q=a%00b",
    "namespace-filter": "/api/v1/records?namespace=a%00b",
    "source-filter": "/api/v1/records?source=a%00b",
    "project-filter": "/api/v1/records?project=a%00b",
    "query-name": "/api/v1/records?a%00b=1",
    "candidate-ref": record_path(ADR_UUID, "a%00b"),
    "namespace-segment": record_path(ADR_UUID, namespace="a%00b"),
}


@pytest.mark.parametrize("url", WITH_NUL.values(), ids=WITH_NUL.keys())
def test_nul_is_an_invalid_parameter(client: TestClient, url: str) -> None:
    """Ensure a NUL answers 422 with the API's cache headers."""
    response = client.get(url)

    assert (response.status_code, response.json()["code"]) == (
        422,
        "invalid_parameter",
    )
    assert (
        response.headers["cache-control"],
        response.headers["vary"],
    ) == ("no-store", "Cookie, Authorization")


def test_request_without_nul_is_unaffected(client: TestClient) -> None:
    """Ensure the same parameters without a NUL reach the route."""
    response = client.get("/api/v1/records?q=a%01b&namespace=test")

    assert (response.status_code, response.json()["total"]) == (200, 0)
