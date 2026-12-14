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


@pytest.fixture
def configured(tmp_path: Path, test_settings: Settings) -> Settings:
    """
    Point the settings at a two-namespace catalog.

    :param tmp_path: Temporary directory.
    :param test_settings: Test settings.
    :returns: Updated settings.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(CATALOG, encoding="utf-8")
    return test_settings.model_copy(update={"config_file": str(path)})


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
    assert "namespace nope is not configured (configured: alpha, beta)" in err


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
    path = tmp_path / "catalog.yaml"
    path.write_text(
        CATALOG.replace("scope: {groups: [two]}", "scope: {}"),
        encoding="utf-8",
    )
    settings = test_settings.model_copy(update={"config_file": str(path)})

    code, out, _ = run(settings, capsys, "alpha")
    other_code, other_out, _ = run(settings, capsys, "beta")

    assert code == 0
    assert "Problems (0):" in out
    assert "gl-beta" not in out
    assert other_code == 1
    assert "error: sources[1] (gl-beta): disabled" in other_out
