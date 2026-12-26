"""Tests for ``adriano check-config --namespace``."""

from pathlib import Path

import pytest

from app.cli import main
from app.config import Settings

SECRET_VALUE = "glpat-super-secret-value"
CATALOG = """
approval_policies: [{id: global, version: 1, reviewers: {roles: [admin]}}]
namespaces:
  - {id: alpha, title: Alpha, approval_policy: global}
  - {id: beta, title: Beta, approval_policy: global}
sources:
  - id: gl-alpha
    namespace: alpha
    type: gitlab
    base_url: https://gitlab.example.com
    token_env: TOKEN_ALPHA
    scope: {groups: [one]}
    published_ref: '@project-default'
    intake: [poll, push]
    push_tokens_env: [PUSH_ALPHA]
  - id: gl-beta
    namespace: beta
    type: gitlab
    base_url: https://gitlab.example.com
    token_env: TOKEN_BETA
    scope: {groups: [two]}
    published_ref: '@project-default'
    intake: [poll, push]
    push_tokens_env: [PUSH_BETA]
access: {read: [admin], operate: [admin]}
"""


def with_catalog(tmp_path: Path, settings: Settings, text: str) -> Settings:
    """
    Write a catalog file and point the settings at it.

    :param tmp_path: Temporary directory.
    :param settings: Test settings.
    :param text: Catalog YAML.
    :returns: Updated settings.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(text, encoding="utf-8")
    return settings.model_copy(update={"config_file": str(path)})


@pytest.fixture
def configured(tmp_path: Path, test_settings: Settings) -> Settings:
    """
    Point the settings at a two-namespace catalog.

    :param tmp_path: Temporary directory.
    :param test_settings: Test settings.
    :returns: Updated settings.
    """
    return with_catalog(tmp_path, test_settings, CATALOG)


def run(
    settings: Settings, capsys: pytest.CaptureFixture[str], namespace: str
) -> tuple[int, str, str]:
    """
    Run ``check-config --namespace`` and capture both streams.

    :param settings: Settings.
    :param capsys: Capture fixture.
    :param namespace: Namespace to check.
    :returns: Exit code, stdout and stderr.
    """
    code = main(["check-config", "--namespace", namespace], settings=settings)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_unknown_namespace_exits_1(
    configured: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure an unconfigured namespace is an error naming the others."""
    code, out, err = run(configured, capsys, "nope")

    assert code == 1
    assert out == ""
    assert (
        "error: namespace 'nope' is not configured (configured: alpha, beta)"
        in err
    )


def test_catalog_that_did_not_load_exits_1(
    tmp_path: Path, test_settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Ensure a missing file is reported as such, not as a namespace."""
    missing = str(tmp_path / "missing.yaml")
    settings = test_settings.model_copy(update={"config_file": missing})

    code, out, err = run(settings, capsys, "alpha")

    assert code == 1
    assert out == ""
    assert "error: the catalog file did not load (missing): " in err
    assert f"configuration file {missing} not found" in err
    assert "not configured" not in err


def test_missing_secret_exits_1_and_names_only_the_variable(
    configured: Settings,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure a missing token is reported by name and fails the check."""
    monkeypatch.setenv("TOKEN_BETA", SECRET_VALUE)

    code, out, _ = run(configured, capsys, "alpha")

    assert code == 1
    assert "Namespace: alpha (Alpha)" in out
    assert "gl-alpha [gitlab] (namespace: alpha) enabled" in out
    assert "secrets: TOKEN_ALPHA (NOT SET)" in out


def test_every_secret_set_exits_0_without_values_or_push_warnings(
    configured: Settings,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure a complete namespace passes and leaks nothing it should not."""
    monkeypatch.setenv("TOKEN_ALPHA", SECRET_VALUE)

    code, out, err = run(configured, capsys, "alpha")

    assert code == 0
    assert "secrets: TOKEN_ALPHA (set)" in out
    assert SECRET_VALUE not in out + err
    assert "PUSH_ALPHA" not in out
    assert "push token" not in out
    assert "gl-beta" not in out
    assert "TOKEN_BETA" not in out
    assert "Problems (0):" in out


def test_error_in_another_namespace_does_not_fail_this_one(
    tmp_path: Path,
    test_settings: Settings,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure only the printed problems decide the exit code."""
    monkeypatch.setenv("TOKEN_ALPHA", SECRET_VALUE)
    settings = with_catalog(
        tmp_path,
        test_settings,
        CATALOG.replace("scope: {groups: [two]}", "scope: {}"),
    )

    code, out, _ = run(settings, capsys, "alpha")
    other_code, other_out, _ = run(settings, capsys, "beta")

    assert code == 0
    assert "Problems (0):" in out
    assert "gl-beta" not in out
    assert other_code == 1
    assert "error: sources[1] (gl-beta): disabled" in other_out


def test_namespace_problem_is_shown_to_its_namespace_only(
    tmp_path: Path,
    test_settings: Settings,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure a problem of beta's own entry fails beta, not alpha."""
    monkeypatch.setenv("TOKEN_ALPHA", SECRET_VALUE)
    monkeypatch.setenv("TOKEN_BETA", SECRET_VALUE)
    settings = with_catalog(
        tmp_path,
        test_settings,
        CATALOG.replace(
            "{id: beta, title: Beta, approval_policy: global}",
            "{id: beta, title: Beta, approval_policy: gone}",
        ),
    )

    code, out, _ = run(settings, capsys, "alpha")
    beta_code, beta_out, _ = run(settings, capsys, "beta")

    assert code == 0
    assert "Problems (0):" in out
    assert beta_code == 1
    assert "Problems (1):" in beta_out
    assert "error: namespaces[1] (beta): " in beta_out


def test_file_problem_fails_every_namespace(
    tmp_path: Path,
    test_settings: Settings,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure an error of the file as a whole fails each namespace."""
    monkeypatch.setenv("TOKEN_ALPHA", SECRET_VALUE)
    monkeypatch.setenv("TOKEN_BETA", SECRET_VALUE)
    settings = with_catalog(
        tmp_path, test_settings, CATALOG + "approval_policies: 5\n"
    )

    results = [run(settings, capsys, ns) for ns in ("alpha", "beta")]

    for code, out, _ in results:
        assert code == 1
        assert "error: approval_policies: " in out


def test_push_only_registration_without_its_token_exits_0(
    tmp_path: Path,
    test_settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Ensure a secret is only required where the runner polls."""
    settings = with_catalog(
        tmp_path,
        test_settings,
        CATALOG.replace("intake: [poll, push]", "intake: [push]"),
    )

    code, out, _ = run(settings, capsys, "alpha")

    assert code == 0
    assert "secrets: TOKEN_ALPHA (NOT SET)" in out
    assert "push token" not in out
    assert "Problems (0):" in out
