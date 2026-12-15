"""
Golden tests: errors of the removed `approval_policy` / `rbac` sections.

Delete this file together with the removal of those errors.
"""

from pathlib import Path

from tests._golden.config_cli.helpers import findings, load

APPROVAL_POLICY_ERROR = (
    "error",
    "approval_policy",
    "`approval_policy` was replaced by `approval_policies` and "
    "`namespaces[].approval_policy`; it is ignored",
)
RBAC_ERROR = (
    "error",
    "rbac",
    "`rbac` was replaced by `access` and `namespaces[].access`; it is ignored",
)


def test_removed_sections_are_errors_and_ignored(tmp_path: Path) -> None:
    """Ensure both removed sections error (in file order) and are ignored."""
    config = load(
        tmp_path, "approval_policy: {x: 1}\nrbac: {a: 1}\nnamespaces: []\n"
    )

    assert config.has_errors
    assert findings(config)[:2] == [APPROVAL_POLICY_ERROR, RBAC_ERROR]
    assert config.namespaces == ()
    assert config.approval_policies == ()


def test_removed_sections_with_valid_rest_still_error(tmp_path: Path) -> None:
    """Ensure an otherwise valid file with `rbac` still has an error."""
    config = load(
        tmp_path,
        """
rbac: {read: [admin]}
approval_policies: [{id: g, version: 1, reviewers: {roles: [a]}}]
access: {read: [a]}
namespaces: [{id: ns, title: N, approval_policy: g}]
sources:
  - {id: s, namespace: ns, type: filesystem, root: r, published_ref: l}
""",
    )

    assert findings(config) == [RBAC_ERROR]
    assert config.has_errors
    assert [s.id for s in config.sources] == ["s"]
