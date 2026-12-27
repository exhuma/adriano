"""Tests for ``approval_policies`` and ``spaces[].approval_policy``."""

from pathlib import Path

import pytest

from app.domain.approval import PolicyStatus
from app.domain.issues import Severity
from tests.config_helpers import SOURCE, load, problems

BOARD = "{id: board, version: 2, reviewers: {roles: [adr-reviewer]}}"
OPEN = "{id: open, version: 1, required: false}"


def catalog(policies: str, *spaces: str) -> str:
    """
    Render policies and spaces.

    :param policies: Flow-style entries of ``approval_policies``.
    :param spaces: Flow-style ``spaces`` entries.
    :returns: The YAML text.
    """
    entries = "".join(f"  - {entry}\n" for entry in spaces)
    return f"approval_policies: [{policies}]\nspaces:\n{entries}"


def test_spaces_reference_their_own_or_a_shared_policy(
    tmp_path: Path,
) -> None:
    """Ensure each space resolves the policy it names."""
    config = load(
        tmp_path,
        catalog(
            f"{BOARD}, {OPEN}",
            "{id: a, title: A, approval_policy: board}",
            "{id: b, title: B, approval_policy: open}",
            "{id: c, title: C, approval_policy: board}",
        ),
    )

    board, open_policy = config.approval_policies
    assert (board.id, board.version, board.required) == ("board", 2, True)
    assert (open_policy.id, open_policy.required) == ("open", False)
    assert config.policies() == {"a": board, "b": open_policy, "c": board}
    assert config.policy_for("c") is board
    assert config.policy_config_for("b").status is PolicyStatus.CONFIGURED
    assert problems(config, Severity.ERROR) == {}


def test_unknown_space_has_no_policy(tmp_path: Path) -> None:
    """Ensure a space that is not configured is missing a policy."""
    config = load(
        tmp_path, catalog(BOARD, "{id: a, title: A, approval_policy: board}")
    )

    assert config.policy_for("nope") is None
    missing = config.policy_config_for("nope")
    assert missing.status is PolicyStatus.MISSING
    assert "not configured" in (missing.message or "")
    assert "nope" not in config.policies()


@pytest.mark.parametrize(
    ("space", "fragment"),
    [
        ("{id: a, title: A}", "no approval_policy is set"),
        (
            "{id: a, title: A, approval_policy: nope}",
            "approval policy 'nope' is not configured",
        ),
    ],
)
def test_missing_or_unknown_reference_is_missing(
    tmp_path: Path, space: str, fragment: str
) -> None:
    """Ensure the space stays, with a missing policy and an error."""
    config = load(
        tmp_path,
        catalog(BOARD, space) + "sources:" + SOURCE.format(space="a"),
    )

    (found,) = config.spaces
    assert found.policy.status is PolicyStatus.MISSING
    assert config.policies() == {"a": None}
    assert fragment in problems(config, Severity.ERROR)["spaces[0] (a)"]
    assert [s.id for s in config.sources] == ["s1"]


def test_reference_to_an_invalid_policy_is_invalid(tmp_path: Path) -> None:
    """Ensure an invalid entry is an error and its users are invalid."""
    config = load(
        tmp_path,
        catalog(
            "{id: board, version: 0}",
            "{id: a, title: A, approval_policy: board}",
        ),
    )

    errors = problems(config, Severity.ERROR)
    assert "version" in errors["approval_policies[0] (board)"]
    assert "'board' is invalid" in errors["spaces[0] (a)"]
    assert config.policy_config_for("a").status is PolicyStatus.INVALID
    assert config.approval_policies == ()


def test_duplicate_policy_is_an_error_and_later_entry_is_ignored(
    tmp_path: Path,
) -> None:
    """Ensure the first of two policies with one id wins."""
    config = load(
        tmp_path,
        catalog(
            f"{BOARD}, {{id: board, version: 9}}",
            "{id: a, title: A, approval_policy: board}",
        ),
    )

    assert [p.version for p in config.approval_policies] == [2]
    policy = config.policy_for("a")
    assert policy is not None and policy.version == 2
    error = problems(config, Severity.ERROR)["approval_policies[1] (board)"]
    assert "duplicate id 'board'" in error


def test_entry_without_id_is_reported_and_ignored(tmp_path: Path) -> None:
    """Ensure an entry without an id cannot be referenced."""
    config = load(
        tmp_path,
        catalog(
            f"{{version: 1}}, {BOARD}",
            "{id: a, title: A, approval_policy: board}",
        ),
    )

    assert "approval_policies[0]" in problems(config, Severity.ERROR)
    assert [p.id for p in config.approval_policies] == ["board"]


@pytest.mark.parametrize("section", ["", "approval_policies: []\n"])
def test_missing_or_empty_section_is_an_error(
    tmp_path: Path, section: str
) -> None:
    """Ensure no policy at all is an error and leaves spaces missing."""
    config = load(
        tmp_path,
        section + "spaces: [{id: a, title: A, approval_policy: board}]\n",
    )

    errors = problems(config, Severity.ERROR)
    assert "no approval policies are configured" in errors["approval_policies"]
    assert config.policies() == {"a": None}


def test_section_that_is_not_a_list_is_an_error(tmp_path: Path) -> None:
    """Ensure a mapping instead of a list is reported, not guessed."""
    config = load(
        tmp_path,
        "approval_policies: {id: board, version: 1}\n"
        "spaces: [{id: a, title: A, approval_policy: board}]\n",
    )

    errors = problems(config, Severity.ERROR)
    assert "must be a list" in errors["approval_policies"]
    assert config.policy_config_for("a").status is PolicyStatus.MISSING


def test_unused_policy_is_a_warning(tmp_path: Path) -> None:
    """Ensure a policy no space names is reported as a warning."""
    config = load(
        tmp_path,
        catalog(
            f"{BOARD}, {OPEN}", "{id: a, title: A, approval_policy: board}"
        ),
    )

    warnings = problems(config, Severity.WARNING)
    assert warnings["approval_policies[1] (open)"] == (
        "no space uses this policy"
    )
    assert "approval_policies[0] (board)" not in warnings
    assert [p.id for p in config.approval_policies] == ["board", "open"]


def test_required_policy_without_reviewers_is_a_warning(
    tmp_path: Path,
) -> None:
    """Ensure nobody being able to decide is reported, not refused."""
    config = load(
        tmp_path,
        catalog(
            "{id: board, version: 1}",
            "{id: a, title: A, approval_policy: board}",
        ),
    )

    warnings = problems(config, Severity.WARNING)
    assert "no reviewers" in warnings["approval_policies[0] (board)"]
    assert config.policy_for("a") is not None
