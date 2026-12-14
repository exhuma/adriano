"""Tests for the startup sync (app lifespan) and the ``adriano`` CLI."""

import io
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.cli import main
from app.config import Settings, get_settings
from app.domain.visibility import Visibility
from app.main import create_app
from app.storage.port import PollStatus, RegistrationConfig
from app.storage.postgres.store import PostgresStoreProvider

EXAMPLE = Path(__file__).resolve().parents[3] / "catalog.example.yaml"
POLICY_ONLY = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [r]}}]
namespaces: [{id: ns, title: Namespace, approval_policy: global}]
sources: []
access: {read: [admin], operate: [admin]}
"""


def with_config(settings: Settings, path: Path) -> Settings:
    """
    Point settings at a configuration file.

    :param settings: Test settings.
    :param path: Configuration file.
    :returns: Updated settings.
    """
    return settings.model_copy(update={"config_file": str(path)})


def test_startup_syncs_registrations_and_reports_health(
    test_settings: Settings, engine: Engine, provider: PostgresStoreProvider
) -> None:
    """Ensure the lifespan syncs registrations and /healthz reports it."""
    with engine.begin() as connection:
        # The seeded registrations belong to another namespace.
        connection.execute(text("DELETE FROM source_registration"))
    with provider.unit_of_work() as store:
        store.sync_registrations(
            [
                RegistrationConfig(
                    id="other", namespace="test", type="filesystem", config={}
                )
            ]
        )
    app = create_app()
    settings = with_config(test_settings, EXAMPLE)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        body = client.get("/healthz").json()

    assert body["status"] == "ok"
    assert body["config"] == "ok"
    assert (body["namespaces"], body["policies"]) == (2, "ok")
    assert body["registrations"] == "synced"
    with provider.unit_of_work() as store:
        stored = Visibility.internal(store.stored_namespaces())
        rows = {r.id: r for r in store.list_registrations(visibility=stored)}
    assert rows["central"].enabled is True
    assert rows["central"].config_error is None
    assert rows["central"].last_status is PollStatus.NEVER
    assert rows["gitlab-platform"].enabled is False
    assert "ADRIANO_GITLAB_TOKEN_PLATFORM is not set" in (
        rows["gitlab-platform"].config_error or ""
    )
    assert rows["other"].enabled is False  # seeded, not in the file


def test_startup_survives_a_broken_configuration(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Ensure an unparseable catalog.yaml does not prevent startup."""
    path = tmp_path / "catalog.yaml"
    path.write_text("sources: [", encoding="utf-8")
    app = create_app()
    settings = with_config(test_settings, path)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json()["config"] == "invalid"
    assert response.json()["namespaces"] == 0
    assert response.json()["registrations"] == "skipped"


def test_check_config_exit_codes(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Ensure check-config prints problems and exits non-zero on errors."""
    valid = tmp_path / "catalog.yaml"
    valid.write_text(POLICY_ONLY, encoding="utf-8")
    out = io.StringIO()

    failing = main(
        ["check-config"], settings=with_config(test_settings, EXAMPLE), out=out
    )
    passing = main(
        ["check-config"],
        settings=with_config(test_settings, valid),
        out=io.StringIO(),
    )

    assert failing == 1
    assert (
        "gitlab-platform [gitlab] (namespace: platform) DISABLED"
        in out.getvalue()
    )
    assert "Approval policies (1):" in out.getvalue()
    assert "  architecture-board v1, required=true" in out.getvalue()
    assert passing == 0


def test_check_config_lists_namespaces_and_source_namespaces(
    test_settings: Settings,
) -> None:
    """Ensure check-config shows each namespace's sources and policy."""
    out = io.StringIO()

    main(
        ["check-config"], settings=with_config(test_settings, EXAMPLE), out=out
    )

    text = out.getvalue()
    assert "Namespaces (2):" in text
    assert (
        "  platform: Platform engineering "
        "(2 sources; policy: architecture-board v1)"
    ) in text
    assert (
        "  payments: Payments (1 sources; policy: architecture-board v1)"
    ) in text
    assert "public=false" in text
    assert "public=true" not in text
    assert "central [filesystem] (namespace: platform)" in text
    assert "gitlab-platform [gitlab] (namespace: platform)" in text
    assert "gitlab-payments [gitlab] (namespace: payments)" in text


def test_check_config_shows_public_flags_and_signed_in_operate(
    tmp_path: Path, test_settings: Settings
) -> None:
    """Ensure check-config lists public flags and warns on operate."""
    path = tmp_path / "catalog.yaml"
    path.write_text(
        POLICY_ONLY.replace(
            "approval_policy: global}",
            "approval_policy: global, access: {public: true, "
            "operate: [adriano:signed-in]}}",
        ),
        encoding="utf-8",
    )
    out = io.StringIO()

    code = main(
        ["check-config"], settings=with_config(test_settings, path), out=out
    )

    text = out.getvalue()
    assert code == 0
    assert (
        "    access: read: admin; operate: admin, adriano:signed-in; "
        "public=true"
    ) in text
    assert (
        "  warning: namespaces[0] (ns).access: adriano:signed-in in "
        "operate lets every signed-in user poll the sources and see "
        "their errors"
    ) in text


def test_poll_command_handles_nothing_to_poll_and_unknown_ids(
    tmp_path: Path, test_settings: Settings, provider: PostgresStoreProvider
) -> None:
    """Ensure poll syncs, reports nothing to poll, and rejects bad ids."""
    empty = tmp_path / "catalog.yaml"
    empty.write_text(POLICY_ONLY, encoding="utf-8")
    settings = with_config(test_settings, EXAMPLE)
    out = io.StringIO()

    nothing = main(
        ["poll"], settings=with_config(test_settings, empty), out=out
    )
    unknown = main(["poll", "--source", "nope"], settings=settings)
    # central ([filesystem]) is now a valid, enabled registration (the
    # sample ADR tree arrives in phase 08); gitlab-platform is disabled
    # because its token env var is unset, so it stays "not pollable".
    disabled = main(
        ["poll", "--source", "gitlab-platform"],
        settings=settings,
        out=io.StringIO(),
    )

    assert nothing == 0
    assert "nothing to poll" in out.getvalue()
    assert unknown == 2
    assert disabled == 1
    with provider.unit_of_work() as store:
        stored = Visibility.internal(store.stored_namespaces())
        row = store.get_registration("gitlab-platform", visibility=stored)
    assert row is not None
