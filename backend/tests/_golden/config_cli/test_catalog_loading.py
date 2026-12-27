# ruff: noqa: E501  (pinned output is verbatim, not wrapped)
"""Golden tests: catalog.yaml loading and validation messages."""

from pathlib import Path

from app.catalog_config import (
    ConfigFileStatus,
    Permission,
    load_catalog_config,
)
from app.sources.port import ConfigErrorCode
from app.sources.registry import SourceTypeRegistry
from app.storage.values import IntakeKind
from tests._golden.config_cli.helpers import findings, load

VALID = """
approval_policies:
  - {id: global, version: 1, required: true, reviewers: {roles: [rev]}}
access: {read: [admin, rev], operate: [admin]}
spaces:
  - {id: ns, title: NS, approval_policy: global, access: {read: [r]}}
sources:
  - {id: fs, space: ns, type: filesystem, root: ./root, published_ref: local}
  - id: gl
    space: ns
    type: gitlab
    base_url: https://gl.example.com
    token_env: TOK
    scope: {groups: [a]}
    published_ref: '@project-default'
    intake: [poll, push]
    push_tokens_env: [PT]
"""


def test_valid_config_resolves(tmp_path: Path) -> None:
    """Ensure a valid file resolves spaces, policy, grants, sources."""
    config = load(tmp_path, VALID, {"TOK": "t", "PT": "p"})

    assert config.file_status is ConfigFileStatus.OK
    assert findings(config) == []
    assert not config.has_errors
    assert [n.id for n in config.spaces] == ["ns"]
    assert config.space_title("ns") == "NS"
    assert config.space_title("other") == "other"
    policy = config.policy_for("ns")
    assert policy is not None
    assert (policy.id, policy.version, policy.required) == ("global", 1, True)
    assert config.policy_for("other") is None
    fs, gl = config.sources
    assert (fs.id, fs.type, fs.enabled, fs.pollable) == (
        "fs",
        "filesystem",
        True,
        True,
    )
    assert fs.intake == {IntakeKind.POLL}
    assert fs.path == "doc/decisions"
    assert gl.intake == {IntakeKind.POLL, IntakeKind.PUSH}
    assert gl.published_ref == "@project-default"
    assert gl.binding is not None
    assert gl.binding.required_env == ("TOK",)
    ns = config.spaces[0]
    assert ns.grants.permissions_for(["r"]) == {Permission.READ}
    assert ns.grants.permissions_for(["admin"]) == set(Permission)
    assert ns.grants.public is False


def test_valid_config_without_env_warns_about_push_tokens(
    tmp_path: Path,
) -> None:
    """Ensure unset push token env vars are warnings, not errors."""
    config = load(tmp_path, VALID)

    assert findings(config) == [
        ("warning", "sources[1] (gl)", "push token env var PT is not set"),
        (
            "warning",
            "sources[1] (gl)",
            "push intake is enabled but no push token is set; "
            "every push is refused",
        ),
    ]
    assert not config.has_errors


def test_missing_file(tmp_path: Path) -> None:
    """Ensure a missing file is an empty MISSING configuration."""
    path = tmp_path / "nope.yaml"
    config = load_catalog_config(path, env={}, registry=SourceTypeRegistry())

    assert config.file_status is ConfigFileStatus.MISSING
    assert config.spaces == () and config.sources == ()
    assert findings(config) == [
        (
            "error",
            str(path),
            f"configuration file {path} not found; copy "
            "catalog.example.yaml or set ADRIANO_CONFIG_FILE",
        )
    ]


def test_top_level_not_a_mapping(tmp_path: Path) -> None:
    """Ensure a YAML list at the top level is INVALID."""
    config = load(tmp_path, "- a\n")

    assert config.file_status is ConfigFileStatus.INVALID
    assert findings(config) == [
        ("error", str(tmp_path / "catalog.yaml"), "top level must be a mapping")
    ]


def test_unparseable_yaml(tmp_path: Path) -> None:
    """Ensure broken YAML is INVALID with a 'cannot read' message."""
    config = load(tmp_path, "a: [\n")

    assert config.file_status is ConfigFileStatus.INVALID
    ((severity, location, message),) = findings(config)
    assert severity == "error"
    assert location == str(tmp_path / "catalog.yaml")
    assert message.startswith(f"cannot read {location}: while parsing")


def test_empty_file(tmp_path: Path) -> None:
    """Ensure an empty file loads OK with the three 'nothing' findings."""
    config = load(tmp_path, "")

    assert config.file_status is ConfigFileStatus.OK
    assert findings(config) == [
        (
            "error",
            "approval_policies",
            "no approval policies are configured; every record needs "
            "approval and decisions are refused",
        ),
        (
            "error",
            "spaces",
            "no spaces are configured; no source can be registered",
        ),
        ("warning", "sources", "no sources are configured"),
    ]
    assert config.has_errors


def test_unknown_section_and_space_without_policy(tmp_path: Path) -> None:
    """Ensure unknown sections warn and a policy-less space errors."""
    config = load(tmp_path, "foo: 1\nspaces: [{id: ns, title: N}]\n")

    assert findings(config) == [
        ("warning", "foo", "unknown section is ignored"),
        (
            "error",
            "approval_policies",
            "no approval policies are configured; every record needs "
            "approval and decisions are refused",
        ),
        (
            "error",
            "spaces[0] (ns)",
            "no approval_policy is set; every record needs approval and "
            "decisions are refused",
        ),
        (
            "warning",
            "spaces[0] (ns).access",
            "no role can read this space; its records are visible to nobody",
        ),
        ("warning", "sources", "no sources are configured"),
        (
            "warning",
            "spaces[0] (ns)",
            "no source registration uses this space",
        ),
    ]


def test_invalid_source_entries(tmp_path: Path) -> None:
    """Ensure each kind of bad source entry yields its current message."""
    config = load(
        tmp_path,
        """
approval_policies: [{id: g, version: 1, reviewers: {roles: [a]}}]
access: {read: [a]}
spaces: [{id: ns, title: N, approval_policy: g}]
sources:
  - {space: ns, type: filesystem}
  - {id: a, space: nope, type: filesystem, root: x, published_ref: l}
  - {id: b, space: ns, type: bogus, published_ref: l}
  - {id: c, space: ns, type: filesystem}
  - {id: c, space: ns, type: filesystem, root: x, published_ref: l}
  - {id: d, space: ns, type: gitlab, published_ref: m}
  - {id: e, space: ns, type: gitlab, base_url: "http://x", token_env: T, scope: {groups: [g]}, published_ref: m, bogus: 1}
  - notamap
""",
    )

    assert findings(config) == [
        ("error", "sources[0]", "entry has no `id`; it is ignored"),
        (
            "error",
            "sources[1]",
            "entry 'a': `space` is missing or not a configured "
            "space; it is ignored",
        ),
        (
            "error",
            "sources[2] (b)",
            "disabled: unknown source type 'bogus'; supported: "
            "filesystem, gitlab",
        ),
        (
            "error",
            "sources[3] (c)",
            "disabled: published_ref: Field required",
        ),
        ("error", "sources[4]", "duplicate id 'c'; it is ignored"),
        (
            "error",
            "sources[5] (d)",
            "disabled: base_url: Field required; token_env: Field required",
        ),
        (
            "error",
            "sources[6] (e)",
            "disabled: base_url: Value error, must be an https:// URL; "
            "bogus: Extra inputs are not permitted",
        ),
        ("error", "sources[7]", "entry has no `id`; it is ignored"),
    ]
    codes = {s.id: s.config_error_code for s in config.sources}
    assert codes == {
        "b": ConfigErrorCode.UNKNOWN_TYPE,
        "c": ConfigErrorCode.INVALID_SETTINGS,
        "d": ConfigErrorCode.INVALID_SETTINGS,
        "e": ConfigErrorCode.INVALID_SETTINGS,
    }
    assert all(not s.enabled and not s.pollable for s in config.sources)


def test_invalid_spaces_policies_and_access(tmp_path: Path) -> None:
    """Ensure space, policy and access errors keep their wording."""
    config = load(
        tmp_path,
        """
spaces:
  - {id: BAD, title: N}
  - {id: ok}
  - {id: ok2, title: T, approval_policy: nope}
  - {id: ok2, title: T}
  - 5
approval_policies: [{id: p}, {id: q, version: 1, reviewers: {roles: [a]}}]
access: {read: x, public: true}
""",
    )

    assert [n.id for n in config.spaces] == ["ok2"]
    assert findings(config) == [
        (
            "error",
            "approval_policies[0] (p)",
            "invalid, decisions are refused in the spaces that use it: "
            "version: Field required",
        ),
        (
            "error",
            "access",
            "invalid, it grants nothing: read: Input should be a valid list",
        ),
        (
            "error",
            "spaces[0]",
            "invalid, it is ignored: id: String should match pattern "
            "'^[a-z0-9][a-z0-9-]{0,62}$'",
        ),
        (
            "error",
            "spaces[1]",
            "invalid, it is ignored: title: Field required",
        ),
        (
            "error",
            "spaces[2] (ok2)",
            "approval policy 'nope' is not configured; every record needs "
            "approval and decisions are refused",
        ),
        (
            "warning",
            "spaces[2] (ok2).access",
            "no role can read this space; its records are visible to nobody",
        ),
        ("error", "spaces[3] (ok2)", "duplicate id 'ok2'; it is ignored"),
        (
            "error",
            "spaces[4]",
            "invalid, it is ignored: value: Input should be a valid "
            "dictionary or instance of _SpaceEntry",
        ),
        ("warning", "sources", "no sources are configured"),
        (
            "warning",
            "spaces[0] (ok2)",
            "no source registration uses this space",
        ),
        (
            "warning",
            "approval_policies[1] (q)",
            "no space uses this policy",
        ),
    ]
