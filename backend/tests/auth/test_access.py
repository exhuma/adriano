"""Unit tests for the visibilities of :class:`app.auth.access.CallerAccess`."""

from app.auth.access import CallerAccess
from app.domain.visibility import Visibility

#: Reads ``a`` and operates ``b``.
ACCESS = CallerAccess(read=frozenset({"a"}), operate=frozenset({"b"}))


def test_catalog_reads_see_only_read_namespaces() -> None:
    """Ensure the catalog visibility leaves operated namespaces out."""
    assert ACCESS.visibility == Visibility(full=frozenset({"a"}))


def test_sources_listing_sees_read_and_operated_namespaces() -> None:
    """Ensure registrations and counts show for read and for operate."""
    expected = Visibility(full=frozenset({"a", "b"}))

    assert ACCESS.sources_visibility == expected


def test_deciding_sees_only_read_namespaces() -> None:
    """Ensure operate never makes a record decidable."""
    assert ACCESS.decide_visibility == Visibility(full=frozenset({"a"}))


def test_no_grant_sees_nothing() -> None:
    """Ensure a caller without grants gets empty visibilities."""
    access = CallerAccess()

    assert {
        access.visibility,
        access.sources_visibility,
        access.decide_visibility,
    } == {Visibility()}
