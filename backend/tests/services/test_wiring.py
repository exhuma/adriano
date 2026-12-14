"""Tests for the startup sync (app lifespan) and the ``adriano`` CLI."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.cli import main
from app.config import Settings, get_settings
from app.domain.visibility import Visibility
from app.main import create_app
from app.storage.port import PollStatus, RegistrationConfig
from app.storage.postgres.store import PostgresStoreProvider

EXAMPLE = Path(__file__).resolve().parents[3] / "catalog.example.yaml"
#: Sees the namespaces of :data:`EXAMPLE`.
EXAMPLE_NAMESPACES = Visibility.internal(["platform", "payments"])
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
            "platform",
            [
                RegistrationConfig(
                    id="other",
                    namespace="platform",
                    type="filesystem",
                    config={},
                )
            ],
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
        listed = store.list_registrations(visibility=EXAMPLE_NAMESPACES)
        rows = {row.id: row for row in listed}
    assert rows["central"].enabled is True
    assert rows["central"].config_error is None
    assert rows["central"].last_status is PollStatus.NEVER
    # A missing token is a poll problem, not a configuration error.
    assert rows["gitlab-platform"].enabled is True
    assert rows["gitlab-platform"].config_error is None
    # Seeded in a configured namespace, not in the file.
    assert rows["other"].enabled is False


def test_web_has_no_openers(
    test_settings: Settings, engine: Engine, provider: PostgresStoreProvider
) -> None:
    """Ensure the web starts with a GitLab source but opens no source."""
    with engine.begin() as connection:
        # The seeded registrations belong to another namespace.
        connection.execute(text("DELETE FROM source_registration"))
    app = create_app()
    settings = with_config(test_settings, EXAMPLE)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        response = client.get("/healthz")
        config = app.state.catalog.runtime.config

    assert response.status_code == 200
    gitlab = next(s for s in config.sources if s.id == "gitlab-platform")
    assert (gitlab.enabled, gitlab.pollable) == (True, True)
    assert {s.binding.open_adapter for s in config.sources if s.binding} == {
        None
    }
    with provider.unit_of_work() as store:
        stored = store.get_registration(
            "gitlab-platform", visibility=EXAMPLE_NAMESPACES
        )
    assert stored is not None
    assert stored.enabled is True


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
    broken = tmp_path / "broken.yaml"
    broken.write_text(
        POLICY_ONLY.replace(
            "sources: []",
            "sources: [{id: bad, namespace: ns, type: filesystem, "
            "published_ref: local}]",
        ),
        encoding="utf-8",
    )
    out = io.StringIO()

    failing = main(
        ["check-config"], settings=with_config(test_settings, broken), out=out
    )
    passing = main(
        ["check-config"],
        settings=with_config(test_settings, valid),
        out=io.StringIO(),
    )

    assert failing == 1
    assert "bad [filesystem] (namespace: ns) DISABLED" in out.getvalue()
    assert "Approval policies (1):" in out.getvalue()
    assert "  global v1, required=true" in out.getvalue()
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
        ["poll", "--namespace", "ns"],
        settings=with_config(test_settings, empty),
        out=out,
    )
    unknown = main(
        ["poll", "--namespace", "platform", "--source", "nope"],
        settings=settings,
    )
    # gitlab-platform is enabled, but its token env var is unset, so
    # opening the adapter fails and the poll ends "failed".
    failed_out = io.StringIO()
    disabled = main(
        ["poll", "--namespace", "platform", "--source", "gitlab-platform"],
        settings=settings,
        out=failed_out,
    )

    assert nothing == 0
    assert "nothing to poll" in out.getvalue()
    assert unknown == 2
    assert disabled == 1
    assert "token_env_missing" in failed_out.getvalue()
    with provider.unit_of_work() as store:
        row = store.get_registration(
            "gitlab-platform", visibility=EXAMPLE_NAMESPACES
        )
    assert row is not None
    assert row.enabled is True
    assert row.config_error is None


def test_bare_command_prints_help_and_exits_2(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure ``adriano`` without a command prints help, runs nothing."""
    code = main([], out=io.StringIO())

    assert code == 2
    help_text = capsys.readouterr().err
    assert "usage: adriano" in help_text
    commands = (
        "check-config",
        "poll",
        "runner",
        "seed-synthetic",
        "migrate",
        "serve",
    )
    assert all(command in help_text for command in commands)


def test_poll_command_needs_a_namespace(test_settings: Settings) -> None:
    """Ensure poll without --namespace is a usage error (exit 2)."""
    settings = with_config(test_settings, EXAMPLE)

    with pytest.raises(SystemExit) as exited:
        main(["poll"], settings=settings, out=io.StringIO())

    assert exited.value.code == 2


def test_poll_command_refuses_an_unknown_namespace(
    test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure poll of a namespace that is not configured exits 2."""
    settings = with_config(test_settings, EXAMPLE)

    code = main(["poll", "--namespace", "nowhere"], settings=settings)

    assert code == 2
    assert (
        "error: namespace 'nowhere' is not configured "
        "(configured: payments, platform)"
    ) in capsys.readouterr().err


def test_poll_command_refuses_a_catalog_that_did_not_load(
    tmp_path: Path, test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure poll tells a missing catalog file from an unknown namespace."""
    settings = with_config(test_settings, tmp_path / "missing.yaml")

    code = main(["poll", "--namespace", "platform"], settings=settings)

    assert code == 2
    error = capsys.readouterr().err
    assert "error: the catalog file did not load (missing): " in error
    assert "not configured" not in error


def test_poll_command_refuses_a_source_of_another_namespace(
    test_settings: Settings,
    provider: PostgresStoreProvider,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure --source must name a registration of the namespace."""
    settings = with_config(test_settings, EXAMPLE)

    code = main(
        ["poll", "--namespace", "payments", "--source", "central"],
        settings=settings,
        out=io.StringIO(),
    )

    assert code == 2
    error = capsys.readouterr().err
    assert "no source registration 'central' in namespace 'payments'" in error
