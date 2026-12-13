"""Tests for the catalog configuration loader."""

import logging
from pathlib import Path

import pytest

from app.catalog_config import (
    ConfigFileStatus,
    Permission,
    load_catalog_config,
)
from app.composition import log_problems
from app.domain.approval import PolicyStatus
from app.domain.issues import Severity
from app.sources.port import ConfigErrorCode
from app.sources.registry import SourceTypeRegistry, default_registry
from app.storage.values import IntakeKind
from tests.config_helpers import load, problems, registry

SECRET = "s3cr3t-token-value"

NAMESPACES = """
namespaces:
  - id: ns
    title: Namespace
    approval_policy: global
"""

POLICY = """
approval_policies:
  - id: global
    version: 1
    required: true
    reviewers:
      users: ["https://idp.example.com|subject-123"]
      roles: [adr-reviewer]
    allow_self_approval: false
access:
  read: [admin, adr-reviewer]
  operate: [admin]
"""


def test_valid_configuration_loads_everything(tmp_path: Path) -> None:
    """Ensure a valid file yields registrations, policy and grants."""
    config = load(
        tmp_path,
        """
namespaces:
  - id: ns
    title: Namespace
    approval_policy: global
    access: {read: [adr-reader]}
sources:
  - id: one
    namespace: ns
    type: fake
    world: w
    published_ref: main
    path: /doc/decisions/
    intake: [poll, push]
    push_tokens_env: [PUSH_ONE]
"""
        + POLICY,
        env={"PUSH_ONE": SECRET},
    )

    assert config.file_status is ConfigFileStatus.OK
    assert not config.has_errors
    (source,) = config.sources
    assert source.enabled and source.pollable
    assert source.path == "doc/decisions"
    assert source.intake == {IntakeKind.POLL, IntakeKind.PUSH}
    assert [t.get_secret_value() for t in source.push_tokens] == [SECRET]
    assert config.policy_config_for("ns").status is PolicyStatus.CONFIGURED
    policy = config.policy_for("ns")
    assert policy is not None
    assert policy.reviewer_roles == {"adr-reviewer"}
    (namespace,) = config.namespaces
    assert namespace.grants.permissions_for(["adr-reader", "x"]) == {
        Permission.READ
    }
    assert namespace.grants.permissions_for(["admin"]) == set(Permission)


def test_invalid_entry_is_disabled_and_others_keep_working(
    tmp_path: Path,
) -> None:
    """Ensure one bad registration is disabled with a readable error."""
    config = load(
        tmp_path,
        """
namespaces:
  - id: ns
    title: Namespace
    approval_policy: global
sources:
  - id: bad
    namespace: ns
    type: fake
    world: w
  - id: good
    namespace: ns
    type: fake
    world: w
    published_ref: main
"""
        + POLICY,
    )

    bad, good = config.sources
    assert not bad.enabled and not bad.pollable
    assert bad.config_error is not None
    assert "published_ref" in bad.config_error
    assert bad.config_error_code is ConfigErrorCode.INVALID_SETTINGS
    assert good.enabled
    assert good.config_error_code is None
    assert config.has_errors
    stored = {item.id: item for item in config.registration_configs()}
    assert stored["bad"].enabled is False
    assert stored["bad"].config_error == bad.config_error


def test_type_specific_settings_are_validated_by_the_registry(
    tmp_path: Path,
) -> None:
    """Ensure unknown and invalid typed settings disable."""
    config = load(
        tmp_path,
        """
namespaces:
  - id: ns
    title: Namespace
    approval_policy: global
sources:
  - {id: a, namespace: ns, type: svn, published_ref: main}
  - {id: b, namespace: ns, type: gitlab, published_ref: main}
  - {id: c, namespace: ns, type: fake, published_ref: main, world: nowhere}
  - {id: d, namespace: ns, type: fake, published_ref: main, world: w, extra: 1}
"""
        + POLICY,
    )

    errors = {s.id: s.config_error or "" for s in config.sources}
    assert "unknown source type 'svn'" in errors["a"]
    assert "base_url" in errors["b"]
    assert "unknown world" in errors["c"]
    assert "extra" in errors["d"]
    assert not any(s.enabled for s in config.sources)
    codes = {s.id: s.config_error_code for s in config.sources}
    assert codes == {
        "a": ConfigErrorCode.UNKNOWN_TYPE,
        "b": ConfigErrorCode.INVALID_SETTINGS,
        "c": ConfigErrorCode.OTHER,
        "d": ConfigErrorCode.INVALID_SETTINGS,
    }


def test_pending_source_type_is_reported_as_not_available(
    tmp_path: Path,
) -> None:
    """Ensure a known type without an adapter disables readably."""
    path = tmp_path / "catalog.yaml"
    path.write_text(
        "sources:\n"
        "  - {id: a, namespace: ns, type: gitlab, published_ref: main}\n"
        + NAMESPACES
        + POLICY,
        encoding="utf-8",
    )

    config = load_catalog_config(
        path, env={}, registry=SourceTypeRegistry(pending=["gitlab"])
    )

    assert "not available yet" in (config.sources[0].config_error or "")
    assert (
        config.sources[0].config_error_code is ConfigErrorCode.TYPE_UNAVAILABLE
    )


def test_entries_without_usable_id_are_reported_not_stored(
    tmp_path: Path,
) -> None:
    """Ensure missing and duplicate ids are reported and skipped."""
    config = load(
        tmp_path,
        """
namespaces:
  - id: ns
    title: Namespace
    approval_policy: global
sources:
  - {namespace: ns, type: fake, world: w, published_ref: main}
  - {id: x, namespace: ns, type: fake, world: w, published_ref: main}
  - {id: x, namespace: ns, type: fake, world: w, published_ref: dev}
  - just-a-string
"""
        + POLICY,
    )

    assert [s.id for s in config.sources] == ["x"]
    locations = [p.location for p in config.problems]
    assert locations == ["sources[0]", "sources[2]", "sources[3]"]


def test_disabled_entry_keeps_the_id_the_duplicate_check_uses(
    tmp_path: Path,
) -> None:
    """Ensure an invalid padded id is stored stripped and blocks a repeat."""
    entry = '  - {id: " s1", namespace: ns, type: filesystem}\n'
    config = load(tmp_path, NAMESPACES + "sources:\n" + entry * 2 + POLICY)

    assert [(s.id, s.enabled) for s in config.sources] == [("s1", False)]
    errors = problems(config, Severity.ERROR)
    assert errors["sources[1]"] == "duplicate id 's1'; it is ignored"


def test_missing_policy_is_missing_not_not_required(tmp_path: Path) -> None:
    """Ensure no approval_policies yields the missing status."""
    config = load(tmp_path, "sources: []\n" + NAMESPACES)

    policy = config.policy_config_for("ns")
    assert policy.status is PolicyStatus.MISSING
    assert policy.policy is None
    assert policy.message
    assert config.has_errors


@pytest.mark.parametrize(
    "policy",
    [
        "{id: global, version: one}",
        "{id: global, version: 1, required: 'no'}",
        "{id: global, version: 1, reviewers: {users: [nobar]}}",
        "{id: global, version: 1, surprise: true}",
    ],
)
def test_invalid_policy_is_invalid(tmp_path: Path, policy: str) -> None:
    """Ensure malformed policies are invalid with a message."""
    config = load(tmp_path, f"approval_policies: [{policy}]\n" + NAMESPACES)

    status = config.policy_config_for("ns")
    assert status.status is PolicyStatus.INVALID
    assert status.policy is None
    assert status.message
    assert config.approval_policies == ()


@pytest.mark.parametrize(
    ("text", "status"),
    [
        (None, ConfigFileStatus.MISSING),
        ("a: [b", ConfigFileStatus.INVALID),
        ("- a\n- b\n", ConfigFileStatus.INVALID),
    ],
)
def test_unloadable_files_yield_an_empty_configuration(
    tmp_path: Path, text: str | None, status: ConfigFileStatus
) -> None:
    """Ensure missing, broken or non-mapping files never raise."""
    path = tmp_path / "catalog.yaml"
    if text is not None:
        path.write_text(text, encoding="utf-8")

    config = load_catalog_config(path, env={}, registry=registry())

    assert config.file_status is status
    assert config.sources == ()
    assert config.policies() == {}
    assert config.policy_for("ns") is None
    assert config.has_errors


def test_secrets_never_reach_storage_messages_or_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Ensure resolved secrets and inline secret keys are redacted."""
    config = load(
        tmp_path,
        """
namespaces:
  - id: ns
    title: Namespace
    approval_policy: global
sources:
  - id: one
    namespace: ns
    type: fake
    world: w
    published_ref: main
    intake: [push]
    push_tokens_env: [PUSH_ONE, PUSH_UNSET]
  - id: two
    namespace: ns
    type: fake
    world: w
    published_ref: main
    token: inline-secret
"""
        + POLICY,
        env={"PUSH_ONE": SECRET},
    )
    with caplog.at_level(logging.DEBUG):
        log_problems(config)

    stored = {item.id: item for item in config.registration_configs()}
    assert stored["one"].config["push_tokens_env"] == [
        "PUSH_ONE",
        "PUSH_UNSET",
    ]
    assert stored["two"].config["token"] == "***redacted***"
    dumped = repr(config) + repr(config.registration_configs())
    assert SECRET not in dumped
    assert "inline-secret" not in dumped
    assert SECRET not in caplog.text
    assert "inline-secret" not in caplog.text
    warnings = [p for p in config.problems if p.severity is Severity.WARNING]
    assert any("PUSH_UNSET is not set" in p.message for p in warnings)


def test_example_configuration_is_valid_apart_from_unset_secrets() -> None:
    """Ensure catalog.example.yaml only fails on the unset GitLab token."""
    example = Path(__file__).resolve().parents[2] / "catalog.example.yaml"

    config = load_catalog_config(example, env={}, registry=default_registry())

    assert config.file_status is ConfigFileStatus.OK
    (policy,) = config.approval_policies
    assert config.policies() == {"platform": policy, "payments": policy}
    assert [(s.id, s.namespace) for s in config.sources] == [
        ("central", "platform"),
        ("gitlab-platform", "platform"),
        ("gitlab-payments", "payments"),
    ]
    central, *gitlab_sources = config.sources
    assert central.enabled and central.config_error is None
    for gitlab, variable in zip(
        gitlab_sources,
        ["ADRIANO_GITLAB_TOKEN_PLATFORM", "ADRIANO_GITLAB_TOKEN_PAYMENTS"],
        strict=True,
    ):
        assert gitlab.config_error is not None
        assert f"{variable} is not set" in gitlab.config_error
        assert gitlab.config_error_code is ConfigErrorCode.TOKEN_ENV_MISSING


def test_example_configuration_gitlab_entry_is_valid_with_a_token() -> None:
    """Ensure an example gitlab entry validates with its own token only."""
    example = Path(__file__).resolve().parents[2] / "catalog.example.yaml"
    env = {"ADRIANO_GITLAB_TOKEN_PLATFORM": SECRET}

    config = load_catalog_config(example, env=env, registry=default_registry())

    gitlab, payments = config.sources[1:]
    assert gitlab.enabled and gitlab.config_error is None
    assert gitlab.binding is not None
    assert gitlab.binding.in_scope("shop/gateway")
    assert not gitlab.binding.in_scope("shop/ledger")
    assert not payments.enabled
    assert SECRET not in repr(config.registration_configs())
