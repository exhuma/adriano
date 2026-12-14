"""Tests for :class:`app.domain.identity.AdrId`."""

import uuid

import pytest

from app.domain.identity import AdrId

U = uuid.UUID("0b0c2f4e-1234-4abc-8def-0123456789ab")


def test_qualified_text_is_parsed() -> None:
    """Ensure ``<namespace>:<uuid>`` yields the namespace and UUID."""
    assert AdrId.parse(f"team-2:{U}") == AdrId("team-2", U)


def test_str_round_trips_through_parse() -> None:
    """Ensure the stored form parses back to the same identity."""
    adr_id = AdrId("platform", U)

    assert str(adr_id) == f"platform:{U}"
    assert AdrId.parse(str(adr_id)) == adr_id


@pytest.mark.parametrize("text", [str(U), f":{U}"])
def test_unqualified_text_is_rejected(text: str) -> None:
    """Ensure a bare UUID or an empty namespace is not an identity."""
    with pytest.raises(ValueError, match="invalid namespace"):
        AdrId.parse(text)


@pytest.mark.parametrize(
    "prefix", ["Upper", "-lead", "has space", "a" * 64, "ns\n"]
)
def test_invalid_namespace_prefix_is_rejected(prefix: str) -> None:
    """Ensure the namespace pattern is enforced on the prefix."""
    with pytest.raises(ValueError, match="invalid namespace"):
        AdrId.parse(f"{prefix}:{U}")


@pytest.mark.parametrize("rest", ["", "not-a-uuid", f"{U}:{U}"])
def test_invalid_uuid_after_the_prefix_is_rejected(rest: str) -> None:
    """Ensure a malformed UUID after the first ``:`` raises."""
    with pytest.raises(ValueError):
        AdrId.parse(f"ns:{rest}")
