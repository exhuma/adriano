"""Tests for the ``spaces`` section and the source ``space``."""

from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig
from app.domain.issues import Severity
from tests.config_helpers import SOURCE, load, problems


def warnings(config: CatalogConfig) -> list[str]:
    """
    Collect the locations of space and source warnings.

    :param config: Loaded configuration.
    :returns: The locations (policy and access findings are left out).
    """
    return [
        p.location
        for p in config.problems
        if p.severity is Severity.WARNING
        and p.location.startswith(("spaces", "sources"))
        and not p.location.endswith(".access")
    ]


def test_valid_spaces_are_parsed(tmp_path: Path) -> None:
    """Ensure spaces keep their order, ids and titles."""
    config = load(
        tmp_path,
        "spaces:\n"
        "  - {id: platform, title: Platform engineering}\n"
        "  - {id: team-2, title: ' Team 2 '}\n"
        "sources:" + SOURCE.format(space="team-2"),
    )

    assert [(n.id, n.title) for n in config.spaces] == [
        ("platform", "Platform engineering"),
        ("team-2", "Team 2"),
    ]
    found = config.get_space("team-2")
    assert found is not None and found.title == "Team 2"
    assert config.get_space("nope") is None
    assert [s.space for s in config.sources] == ["team-2"]
    assert warnings(config) == ["spaces[0] (platform)"]


@pytest.mark.parametrize("text", ["", "spaces: []\n", "spaces:\n"])
def test_missing_or_empty_section_is_an_error(
    tmp_path: Path, text: str
) -> None:
    """Ensure no space at all is reported as an error."""
    config = load(tmp_path, text)

    assert config.spaces == ()
    assert (
        "no spaces are configured" in problems(config, Severity.ERROR)["spaces"]
    )


def test_duplicate_space_is_an_error_and_later_entry_is_ignored(
    tmp_path: Path,
) -> None:
    """Ensure the first of two spaces with one id wins."""
    config = load(
        tmp_path,
        "spaces:\n  - {id: a, title: First}\n  - {id: a, title: Second}\n",
    )

    assert [(n.id, n.title) for n in config.spaces] == [("a", "First")]
    assert (
        "duplicate id 'a'" in problems(config, Severity.ERROR)["spaces[1] (a)"]
    )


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
def test_invalid_space_entries_are_reported_and_skipped(
    tmp_path: Path, entry: str
) -> None:
    """Ensure a bad id or title skips the entry, not the others."""
    config = load(
        tmp_path, f"spaces:\n  - {entry}\n  - {{id: ok, title: Ok}}\n"
    )

    assert [n.id for n in config.spaces] == ["ok"]
    assert "spaces[0]" in problems(config, Severity.ERROR)


def test_source_without_space_is_reported_and_not_stored(
    tmp_path: Path,
) -> None:
    """Ensure an entry without a space is skipped like one without id."""
    text = "spaces: [{id: a, title: A}]\nsources:" + SOURCE.format(
        space="a"
    ).replace("    space: a\n", "")

    config = load(tmp_path, text)

    assert config.sources == ()
    assert (
        "`space` is missing" in problems(config, Severity.ERROR)["sources[0]"]
    )
    assert config.sources == ()


def test_source_with_unknown_space_is_reported_and_not_stored(
    tmp_path: Path,
) -> None:
    """Ensure an unconfigured space skips the entry."""
    config = load(
        tmp_path,
        "spaces: [{id: a, title: A}]\nsources:" + SOURCE.format(space="b"),
    )

    assert config.sources == ()
    assert (
        "not a configured space"
        in problems(config, Severity.ERROR)["sources[0]"]
    )


def test_space_never_reaches_the_type_options_or_the_stored_config(
    tmp_path: Path,
) -> None:
    """Ensure the declared field is not passed on as a type option."""
    config = load(
        tmp_path,
        "spaces: [{id: a, title: A}]\nsources:" + SOURCE.format(space="a"),
    )

    (source,) = config.sources
    assert source.enabled and source.config_error is None
    assert "space" not in source.config
    (stored,) = [s.to_storage() for s in config.sources]
    assert stored.space == "a"
    assert set(problems(config, Severity.ERROR)) <= {
        "approval_policies",
        "spaces[0] (a)",
    }
    assert warnings(config) == []


def test_spaces_section_must_be_a_list(tmp_path: Path) -> None:
    """Ensure a mapping instead of a list is one error and no spaces."""
    config = load(tmp_path, "spaces: {id: ns, title: Space}\n")

    assert config.spaces == ()
    assert (
        problems(config, Severity.ERROR)["spaces"] == "must be a list of spaces"
    )


def test_space_title_falls_back_to_the_id(tmp_path: Path) -> None:
    """Ensure facets of a space no longer configured show its id."""
    config = load(tmp_path, "spaces:\n  - {id: platform, title: Platform}\n")

    assert config.space_title("platform") == "Platform"
    assert config.space_title("retired") == "retired"
