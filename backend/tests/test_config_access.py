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


def test_namespace_block_makes_it_public(tmp_path: Path) -> None:
    """Ensure public: true in a namespace's block makes it public alone."""
    text = NAMESPACES.replace("operate: [operator]", "public: true")
    config = load(tmp_path, POLICY + TOP_LEVEL + text)

    assert {ns: g.public for ns, g in grants(config).items()} == {
        "a": True,
        "b": False,
    }
    assert not config.has_errors


def test_public_in_top_level_block_is_an_error(tmp_path: Path) -> None:
    """Ensure top-level public is an error, ignored, and the rest applies."""
    top_level = TOP_LEVEL + "  public: true\n"
    config = load(tmp_path, POLICY + top_level + NAMESPACES)

    errors = problems(config, Severity.ERROR)

    assert errors["access"] == (
        "`public` is set per namespace, in namespaces[].access, never for "
        "every namespace; it is ignored here"
    )
    assert not config.access.public
    assert not any(g.public for g in grants(config).values())
    assert grants(config)["b"].read == {"admin"}


def test_public_must_be_a_boolean(tmp_path: Path) -> None:
    """Ensure a quoted public flag invalidates the block (fails closed)."""
    text = NAMESPACES.replace("operate: [operator]", 'public: "true"')
    config = load(tmp_path, POLICY + text)

    errors = problems(config, Severity.ERROR)

    assert grants(config)["a"] == Grants()
    assert errors["namespaces[0] (a).access"].startswith(
        "invalid, it grants nothing: "
    )


@pytest.mark.parametrize(
    ("text", "location"),
    [
        (
            NAMESPACES.replace("[operator]", "[operator, adriano:signed-in]"),
            "namespaces[0] (a).access",
        ),
        (
            TOP_LEVEL.replace(
                "operate: [admin]", "operate: [adriano:signed-in]"
            )
            + NAMESPACES,
            "access",
        ),
    ],
)
def test_signed_in_role_in_operate_is_a_warning(
    tmp_path: Path, text: str, location: str
) -> None:
    """Ensure the pseudo-role in operate is reported where it is granted."""
    config = load(tmp_path, POLICY + text)

    found = messages(config, Severity.WARNING)

    assert (
        f"{location}: adriano:signed-in in operate lets every signed-in "
        "user poll the sources and see their errors"
    ) in found


def test_signed_in_role_reads_for_every_reviewer(tmp_path: Path) -> None:
    """Ensure read for every signed-in user leaves no warning about b."""
    text = NAMESPACES.replace(
        "approval_policy: board\nsources:",
        "approval_policy: board\n    access: {read: [adriano:signed-in]}\n"
        "sources:",
    )
    config = load(tmp_path, POLICY + text)

    found = messages(config, Severity.WARNING)

    assert grants(config)["b"].read == {"adriano:signed-in"}
    assert [m for m in found if m.startswith("namespaces[1]")] == []


def test_public_namespace_nobody_can_read_is_a_warning(
    tmp_path: Path,
) -> None:
    """Ensure a public namespace without read says only published shows."""
    text = NAMESPACES.replace(
        "approval_policy: board\nsources:",
        "approval_policy: board\n    access: {public: true}\nsources:",
    )
    config = load(tmp_path, POLICY + text)

    found = messages(config, Severity.WARNING)

    assert (
        "namespaces[1] (b).access: no role can read this namespace; only "
        "its published records are visible, to everyone"
    ) in found
