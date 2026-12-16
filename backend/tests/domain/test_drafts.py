"""Tests for the ``draft`` header field (``app.domain.records``)."""

import pytest

from app.domain.hashing import content_digest
from app.domain.issues import IssueCode, Severity
from app.domain.records import parse_record
from app.domain.values import RecordKind
from tests.domain.test_records import NAME, NS, UUID_A, UUID_B, doc

_HEADER = f"uuid: {UUID_A}\ntitle: Use PostgreSQL\ndecision-date: 2024-12-24\n"
_ERRATUM_HEADER = (
    f"uuid: {UUID_A}\nerratum-for: {UUID_B}\ntype: editorial\n"
    "date: 2024-12-24\n"
)
_ERRATUM_BODY = "## Corrected text\n\nFixed.\n"


def test_record_without_the_field_is_not_a_draft() -> None:
    """Ensure a record without ``draft`` is not a draft."""
    record = parse_record(doc(_HEADER), filename=NAME, namespace=NS)

    assert record.draft is False


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("true", True),
        ("false", False),
        ("True", True),
        ("yes", True),
        ("no", False),
        ("on", True),
        ("off", False),
    ],
)
def test_yaml_boolean_sets_the_flag(value: str, expected: bool) -> None:
    """Ensure every YAML 1.1 boolean spelling sets the flag."""
    record = parse_record(
        doc(f"{_HEADER}draft: {value}\n"), filename=NAME, namespace=NS
    )

    assert (record.draft, record.issues) == (expected, ())


@pytest.mark.parametrize(
    "value",
    ['"true"', "'false'", "1", "0", "maybe", "", "[true]"],
)
def test_invalid_value_is_an_error(value: str) -> None:
    """Ensure a value that is not a YAML boolean is a field type error."""
    record = parse_record(
        doc(f"{_HEADER}draft: {value}\n"), filename=NAME, namespace=NS
    )

    (issue,) = record.issues
    assert (issue.code, issue.severity) == (
        IssueCode.BAD_FIELD_TYPE,
        Severity.ERROR,
    )
    assert issue.message.startswith("`draft` must be true or false")


@pytest.mark.parametrize("value", ['"false"', "0", "", "nope"])
def test_invalid_value_makes_a_draft(value: str) -> None:
    """Ensure an invalid value fails closed: the record is a draft."""
    record = parse_record(
        doc(f"{_HEADER}draft: {value}\n"), filename=NAME, namespace=NS
    )

    assert record.draft is True


def test_erratum_can_be_a_draft() -> None:
    """Ensure ``draft`` is understood on an erratum too."""
    raw = doc(f"{_ERRATUM_HEADER}draft: true\n", _ERRATUM_BODY)

    record = parse_record(raw, filename=NAME, namespace=NS)

    assert (record.record_kind, record.draft, record.issues) == (
        RecordKind.ERRATUM,
        True,
        (),
    )


def test_removing_the_flag_changes_the_digest() -> None:
    """Ensure the flag is part of the content digest."""
    draft = doc(f"{_HEADER}draft: true\n")
    final = doc(_HEADER)

    assert content_digest(draft) != content_digest(final)
