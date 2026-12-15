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
namespaces:
  - {id: ns, title: NS, approval_policy: global, access: {read: [r]}}
sources:
  - {id: fs, namespace: ns, type: filesystem, root: ./root, published_ref: local}
  - id: gl
    namespace: ns
    type: gitlab
    base_url: https://gl.example.com
    token_env: TOK
    scope: {groups: [a]}
    published_ref: '@project-default'
    intake: [poll, push]
    push_tokens_env: [PT]
"""


def test_valid_config_resolves(tmp_path: Path) -> None:
    """Ensure a valid file resolves namespaces, policy, grants, sources."""
    config = load(tmp_path, VALID, {"TOK": "t", "PT": "p"})

    assert config.file_status is ConfigFileStatus.OK
    assert findings(config) == []
    assert not config.has_errors
    assert [n.id for n in config.namespaces] == ["ns"]
    assert config.namespace_title("ns") == "NS"
    assert config.namespace_title("other") == "other"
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
    ns = config.namespaces[0]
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
    assert config.namespaces == () and config.sources == ()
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
            "namespaces",
            "no namespaces are configured; no source can be registered",
        ),
        ("warning", "sources", "no sources are configured"),
    ]
    assert config.has_errors


def test_unknown_section_and_namespace_without_policy(tmp_path: Path) -> None:
    """Ensure unknown sections warn and a policy-less namespace errors."""
    config = load(tmp_path, "foo: 1\nnamespaces: [{id: ns, title: N}]\n")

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
            "namespaces[0] (ns)",
            "no approval_policy is set; every record needs approval and "
            "decisions are refused",
        ),
        (
            "warning",
            "namespaces[0] (ns).access",
            "no role can read this namespace; its records are visible to "
            "nobody",
        ),
        ("warning", "sources", "no sources are configured"),
        (
            "warning",
            "namespaces[0] (ns)",
            "no source registration uses this namespace",
        ),
    ]


def test_invalid_source_entries(tmp_path: Path) -> None:
    """Ensure each kind of bad source entry yields its current message."""
    config = load(
        tmp_path,
        """
approval_policies: [{id: g, version: 1, reviewers: {roles: [a]}}]
access: {read: [a]}
namespaces: [{id: ns, title: N, approval_policy: g}]
sources:
  - {namespace: ns, type: filesystem}
  - {id: a, namespace: nope, type: filesystem, root: x, published_ref: l}
  - {id: b, namespace: ns, type: bogus, published_ref: l}
  - {id: c, namespace: ns, type: filesystem}
  - {id: c, namespace: ns, type: filesystem, root: x, published_ref: l}
  - {id: d, namespace: ns, type: gitlab, published_ref: m}
  - {id: e, namespace: ns, type: gitlab, base_url: "http://x", token_env: T, scope: {groups: [g]}, published_ref: m, bogus: 1}
  - notamap
""",
    )

    assert findings(config) == [
        ("error", "sources[0]", "entry has no `id`; it is ignored"),
        (
            "error",
            "sources[1]",
            "entry 'a': `namespace` is missing or not a configured "
            "namespace; it is ignored",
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


def test_invalid_namespaces_policies_and_access(tmp_path: Path) -> None:
    """Ensure namespace, policy and access errors keep their wording."""
    config = load(
        tmp_path,
        """
namespaces:
  - {id: BAD, title: N}
  - {id: ok}
  - {id: ok2, title: T, approval_policy: nope}
  - {id: ok2, title: T}
  - 5
approval_policies: [{id: p}, {id: q, version: 1, reviewers: {roles: [a]}}]
access: {read: x, public: true}
""",
    )

    assert [n.id for n in config.namespaces] == ["ok2"]
    assert findings(config) == [
        (
            "error",
            "approval_policies[0] (p)",
            "invalid, decisions are refused in the namespaces that use it: "
            "version: Field required",
        ),
        (
            "error",
            "access",
            "invalid, it grants nothing: read: Input should be a valid list",
        ),
        (
            "error",
            "namespaces[0]",
            "invalid, it is ignored: id: String should match pattern "
            "'^[a-z0-9][a-z0-9-]{0,62}$'",
        ),
        (
            "error",
            "namespaces[1]",
            "invalid, it is ignored: title: Field required",
        ),
        (
            "error",
            "namespaces[2] (ok2)",
            "approval policy 'nope' is not configured; every record needs "
            "approval and decisions are refused",
        ),
        (
            "warning",
            "namespaces[2] (ok2).access",
            "no role can read this namespace; its records are visible to "
            "nobody",
        ),
        ("error", "namespaces[3] (ok2)", "duplicate id 'ok2'; it is ignored"),
        (
            "error",
            "namespaces[4]",
            "invalid, it is ignored: value: Input should be a valid "
            "dictionary or instance of _NamespaceEntry",
        ),
        ("warning", "sources", "no sources are configured"),
        (
            "warning",
            "namespaces[0] (ok2)",
            "no source registration uses this namespace",
        ),
        (
            "warning",
            "approval_policies[1] (q)",
            "no namespace uses this policy",
        ),
    ]


def test_pending_type_is_type_unavailable(tmp_path: Path) -> None:
    """Ensure a known type without adapter is disabled as unavailable."""
    path = tmp_path / "catalog.yaml"
    path.write_text(
        """
approval_policies: [{id: g, version: 1, reviewers: {roles: [a]}}]
access: {read: [a]}
namespaces: [{id: ns, title: N, approval_policy: g}]
sources:
  - {id: s, namespace: ns, type: gitlab, published_ref: m}
""",
        encoding="utf-8",
    )
    config = load_catalog_config(
        path, env={}, registry=SourceTypeRegistry(pending=["gitlab"])
    )

    (source,) = config.sources
    assert not source.enabled
    assert source.config_error_code is ConfigErrorCode.TYPE_UNAVAILABLE
    assert source.config_error == (
        "source type 'gitlab' is not available yet in this build "
        "(its adapter is not implemented)"
    )
