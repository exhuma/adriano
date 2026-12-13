"""Tests for the ``access`` grants of ``catalog.yaml``."""

from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig, Grants, Permission
from app.domain.issues import Severity
from tests.config_helpers import SOURCE, load, problems

POLICY = """
approval_policies:
  - id: board
    version: 1
    reviewers: {roles: [reviewer]}
"""

#: Namespace ``a`` grants read to ``reader`` and ``reviewer`` and
#: operate to ``operator``; ``b`` grants nothing of its own.
NAMESPACES = """
namespaces:
  - id: a
    title: A
    approval_policy: board
    access:
      read: [reader, reviewer]
      operate: [operator]
  - id: b
    title: B
    approval_policy: board
sources:""" + SOURCE.format(namespace="a")

TOP_LEVEL = """
access:
  read: [admin]
  operate: [admin]
"""


def grants(config: CatalogConfig) -> dict[str, Grants]:
    """
    Collect the grants of every namespace.

    :param config: Loaded configuration.
    :returns: Namespace id to grants.
    """
    return {namespace.id: namespace.grants for namespace in config.namespaces}


def messages(config: CatalogConfig, severity: Severity) -> list[str]:
    """
    Collect the access findings of one severity.

    :param config: Loaded configuration.
    :param severity: Error or warning.
    :returns: ``<location>: <message>`` of every finding about access.
    """
    return [
        f"{p.location}: {p.message}"
        for p in config.problems
        if p.severity is severity and p.location.endswith("access")
    ]


def test_top_level_grants_apply_to_every_namespace(tmp_path: Path) -> None:
    """Ensure each namespace has its own grants plus the top-level ones."""
    config = load(tmp_path, POLICY + TOP_LEVEL + NAMESPACES)

    assert config.access == Grants(
        read=frozenset({"admin"}), operate=frozenset({"admin"})
    )
    assert grants(config) == {
        "a": Grants(
            read=frozenset({"admin", "reader", "reviewer"}),
            operate=frozenset({"admin", "operator"}),
        ),
        "b": config.access,
    }
    assert not config.has_errors


def test_operate_does_not_grant_read(tmp_path: Path) -> None:
    """Ensure a role with operate only is not granted read."""
    config = load(tmp_path, POLICY + NAMESPACES)

    granted = grants(config)["a"].permissions_for(["operator"])

    assert granted == {Permission.OPERATE}


def test_missing_blocks_grant_nothing(tmp_path: Path) -> None:
    """Ensure no access block means nobody may read or operate."""
    config = load(tmp_path, POLICY + NAMESPACES)

    assert config.access == Grants()
    assert grants(config)["b"] == Grants()
    assert grants(config)["b"].permissions_for(["reader", "admin"]) == set()


def test_namespace_nobody_can_read_is_a_warning(tmp_path: Path) -> None:
    """Ensure a namespace without any read grant is reported."""
    config = load(tmp_path, POLICY + NAMESPACES)

    found = messages(config, Severity.WARNING)

    assert found == [
        "namespaces[1] (b).access: no role can read this namespace; its "
        "records are visible to nobody",
        "namespaces[1] (b).access: role reviewer reviews namespace b but "
        "cannot read it; deciding needs read",
    ]


def test_reviewer_without_read_is_a_warning(tmp_path: Path) -> None:
    """Ensure a reviewer role that cannot read the namespace is reported."""
    config = load(tmp_path, POLICY + TOP_LEVEL + NAMESPACES)

    found = messages(config, Severity.WARNING)

    assert found == [
        "namespaces[1] (b).access: role reviewer reviews namespace b but "
        "cannot read it; deciding needs read"
    ]


@pytest.mark.parametrize(
    "block",
    [
        "access: [admin]",
        "access: {read: admin}",
        "access: {read: [admin], review: [admin]}",
        "access: {read: ['']}",
    ],
)
def test_invalid_top_level_block_grants_nothing(
    tmp_path: Path, block: str
) -> None:
    """Ensure an invalid top-level block is an error and grants nothing."""
    config = load(tmp_path, POLICY + block + "\n" + NAMESPACES)

    assert config.access == Grants()
    assert grants(config)["b"] == Grants()
    assert "access" in problems(config, Severity.ERROR)
    assert problems(config, Severity.ERROR)["access"].startswith(
        "invalid, it grants nothing: "
    )


def test_invalid_namespace_block_grants_nothing(tmp_path: Path) -> None:
    """Ensure an invalid namespace block is an error; the namespace stays."""
    text = NAMESPACES.replace("operate: [operator]", "operate: operator")
    config = load(tmp_path, POLICY + TOP_LEVEL + text)

    errors = problems(config, Severity.ERROR)

    assert grants(config)["a"] == config.access
    assert [s.namespace for s in config.sources] == ["a"]
    assert errors["namespaces[0] (a).access"].startswith(
        "invalid, it grants nothing: "
    )


def test_rbac_section_is_replaced_and_ignored(tmp_path: Path) -> None:
    """Ensure the former rbac section is an error and grants nothing."""
    rbac = "rbac:\n  roles:\n    admin: [read, operate]\n"
    config = load(tmp_path, POLICY + rbac + NAMESPACES)

    errors = problems(config, Severity.ERROR)

    assert errors["rbac"] == (
        "`rbac` was replaced by `access` and `namespaces[].access`; "
        "it is ignored"
    )
    assert config.access == Grants()
    assert grants(config)["b"].permissions_for(["admin"]) == set()
