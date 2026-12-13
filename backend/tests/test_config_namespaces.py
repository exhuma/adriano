"""Tests for the ``namespaces`` section and the source ``namespace``."""

from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig
from app.domain.issues import Severity
from tests.config_helpers import load

SOURCE = """
  - id: s1
    namespace: {namespace}
    type: filesystem
    root: ./root
    published_ref: local
"""


def warnings(config: CatalogConfig) -> list[str]:
    """
    Collect the locations of namespace and source warnings.

    :param config: Loaded configuration.
    :returns: The locations (policy and RBAC findings are left out).
    """
    return [
        p.location
        for p in config.problems
        if p.severity is Severity.WARNING
        and p.location.startswith(("namespaces", "sources"))
    ]


def errors(config: CatalogConfig) -> dict[str, str]:
    """
    Collect the error messages by location.

    :param config: Loaded configuration.
    :returns: Location to message.
    """
    return {
        p.location: p.message
        for p in config.problems
        if p.severity is Severity.ERROR
    }


def test_valid_namespaces_are_parsed(tmp_path: Path) -> None:
    """Ensure namespaces keep their order, ids and titles."""
    config = load(
        tmp_path,
        "namespaces:\n"
        "  - {id: platform, title: Platform engineering}\n"
        "  - {id: team-2, title: ' Team 2 '}\n"
        "sources:" + SOURCE.format(namespace="team-2"),
    )

    assert [(n.id, n.title) for n in config.namespaces] == [
        ("platform", "Platform engineering"),
        ("team-2", "Team 2"),
    ]
    found = config.get_namespace("team-2")
    assert found is not None and found.title == "Team 2"
    assert config.get_namespace("nope") is None
    assert [s.namespace for s in config.sources] == ["team-2"]
    assert warnings(config) == ["namespaces[0] (platform)"]


@pytest.mark.parametrize("text", ["", "namespaces: []\n", "namespaces:\n"])
def test_missing_or_empty_section_is_an_error(
    tmp_path: Path, text: str
) -> None:
    """Ensure no namespace at all is reported as an error."""
    config = load(tmp_path, text)

    assert config.namespaces == ()
    assert "no namespaces are configured" in errors(config)["namespaces"]


def test_duplicate_namespace_is_an_error_and_later_entry_is_ignored(
    tmp_path: Path,
) -> None:
    """Ensure the first of two namespaces with one id wins."""
    config = load(
        tmp_path,
        "namespaces:\n  - {id: a, title: First}\n  - {id: a, title: Second}\n",
    )

    assert [(n.id, n.title) for n in config.namespaces] == [("a", "First")]
    assert "duplicate id 'a'" in errors(config)["namespaces[1] (a)"]


@pytest.mark.parametrize(
    "entry",
    [
        "{id: Upper, title: X}",
        "{id: 'a:b', title: X}",
        "{id: -a, title: X}",
        "{id: " + "a" * 64 + ", title: X}",
        "{id: a, title: ''}",
        "{id: a, title: '  '}",
        "{id: a}",
        "{title: X}",
        "{id: a, title: X, surprise: 1}",
        "just-a-string",
    ],
)
def test_invalid_namespace_entries_are_reported_and_skipped(
    tmp_path: Path, entry: str
) -> None:
    """Ensure a bad id or title skips the entry, not the others."""
    config = load(
        tmp_path, f"namespaces:\n  - {entry}\n  - {{id: ok, title: Ok}}\n"
    )

    assert [n.id for n in config.namespaces] == ["ok"]
    assert "namespaces[0]" in errors(config)


def test_source_without_namespace_is_reported_and_not_stored(
    tmp_path: Path,
) -> None:
    """Ensure an entry without a namespace is skipped like one without id."""
    text = "namespaces: [{id: a, title: A}]\nsources:" + SOURCE.format(
        namespace="a"
    ).replace("    namespace: a\n", "")

    config = load(tmp_path, text)

    assert config.sources == ()
    assert "`namespace` is missing" in errors(config)["sources[0]"]
    assert config.registration_configs() == []


def test_source_with_unknown_namespace_is_reported_and_not_stored(
    tmp_path: Path,
) -> None:
    """Ensure an unconfigured namespace skips the entry."""
    config = load(
        tmp_path,
        "namespaces: [{id: a, title: A}]\n"
        "sources:" + SOURCE.format(namespace="b"),
    )

    assert config.sources == ()
    assert "not a configured namespace" in errors(config)["sources[0]"]


def test_namespace_never_reaches_the_type_options_or_the_stored_config(
    tmp_path: Path,
) -> None:
    """Ensure the declared field is not passed on as a type option."""
    config = load(
        tmp_path,
        "namespaces: [{id: a, title: A}]\n"
        "sources:" + SOURCE.format(namespace="a"),
    )

    (source,) = config.sources
    assert source.enabled and source.config_error is None
    assert "namespace" not in source.config
    (stored,) = config.registration_configs()
    assert stored.namespace == "a"
    assert set(errors(config)) <= {"approval_policies", "namespaces[0] (a)"}
    assert warnings(config) == []


def test_namespaces_section_must_be_a_list(tmp_path: Path) -> None:
    """Ensure a mapping instead of a list is one error and no namespaces."""
    config = load(tmp_path, "namespaces: {id: ns, title: Namespace}\n")

    assert config.namespaces == ()
    assert errors(config)["namespaces"] == "must be a list of namespaces"


def test_namespace_title_falls_back_to_the_id(tmp_path: Path) -> None:
    """Ensure facets of a namespace no longer configured show its id."""
    config = load(
        tmp_path, "namespaces:\n  - {id: platform, title: Platform}\n"
    )

    assert config.namespace_title("platform") == "Platform"
    assert config.namespace_title("retired") == "retired"
