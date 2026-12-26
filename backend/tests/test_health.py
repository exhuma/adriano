"""Tests for the ``GET /healthz`` route."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app


def test_healthz_reports_ok_when_database_is_reachable(
    client: TestClient,
) -> None:
    """Ensure /healthz returns 200 and status ok with a live database."""
    response = client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["config"] == "missing"
    assert (body["namespaces"], body["policies"]) == (0, "ok")
    assert body["registrations"] == "skipped"


def test_healthz_reports_degraded_with_an_unreachable_database(
    test_settings: Settings,
) -> None:
    """Ensure /healthz returns 503 when the database is unreachable."""
    broken_settings = test_settings.model_copy(
        update={
            "database_url": "postgresql://adriano:adriano@localhost:1/adriano"
        }
    )
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: broken_settings

    with TestClient(app) as broken_client:
        response = broken_client.get("/healthz")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "unavailable"
    assert body["runners"] is None


def test_healthz_and_openapi_report_the_version(
    test_settings: Settings,
) -> None:
    """Ensure /healthz and the OpenAPI info carry ADRIANO_VERSION."""
    settings = test_settings.model_copy(update={"version": "2026.10.21"})
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as versioned_client:
        health = versioned_client.get("/healthz").json()
        schema = versioned_client.get("/openapi.json").json()

    assert health["version"] == "2026.10.21"
    assert schema["info"]["version"] == "2026.10.21"


@pytest.mark.parametrize(
    ("second", "policies"),
    [("approval_policy: board", "ok"), ("approval_policy: nope", "problems")],
)
def test_healthz_reports_namespace_policies_without_ids(
    test_settings: Settings, tmp_path: Path, second: str, policies: str
) -> None:
    """Ensure /healthz counts namespaces and flags missing policies."""
    path = tmp_path / "catalog.yaml"
    path.write_text(
        "approval_policies: [{id: board, version: 1}]\n"
        "namespaces:\n"
        "  - {id: secret-alpha, title: A, approval_policy: board}\n"
        f"  - {{id: secret-beta, title: B, {second}}}\n",
        encoding="utf-8",
    )
    settings = test_settings.model_copy(update={"config_file": str(path)})
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as configured:
        response = configured.get("/healthz")

    body = response.json()
    assert (body["namespaces"], body["policies"]) == (2, policies)
    assert "policy" not in body
    assert "secret" not in response.text
    assert "board" not in response.text
