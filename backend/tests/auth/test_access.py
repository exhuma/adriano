"""What the permissions and settings of a space give a caller."""

import pytest

from app.auth.access import CallerAccess, Permission, SpaceAccess, space_access
from app.domain.space_settings import SpaceSettings, SpaceVisibility
from app.domain.visibility import Visibility

READ, REVIEW, MANAGE = Permission.READ, Permission.REVIEW, Permission.MANAGE
MEMBERS = SpaceVisibility.MEMBERS
SIGNED_IN = SpaceVisibility.SIGNED_IN
PUBLIC = SpaceVisibility.PUBLIC


@pytest.mark.parametrize(
    ("visibility", "held", "signed_in", "expected"),
    [
        # Reviewing and managing include reading, and nothing else.
        (MEMBERS, {"read"}, True, {READ}),
        (MEMBERS, {"review"}, True, {READ, REVIEW}),
        (MEMBERS, {"manage"}, True, {READ, MANAGE}),
        # Who holds nothing learns only of open spaces: everybody signed
        # in reads one kind, everybody sees the other, published only.
        (MEMBERS, (), True, None),
        (SIGNED_IN, (), True, {READ}),
        (SIGNED_IN, (), False, None),
        (PUBLIC, (), True, set()),
        (PUBLIC, (), False, set()),
        # A reader of a public space reads all of it.
        (PUBLIC, {"read"}, True, {READ}),
    ],
)
def test_permissions_of_a_caller(
    visibility: SpaceVisibility,
    held: set[str],
    signed_in: bool,
    expected: set[Permission] | None,
) -> None:
    """Ensure each setting opens a space to nobody but those it names."""
    settings = SpaceSettings(visibility=visibility)

    assert space_access(held, settings, signed_in=signed_in) == expected


def _space(slug: str, *permissions: Permission) -> SpaceAccess:
    """
    Build a space as a caller sees it.

    :param slug: Short name.
    :param permissions: What the caller may do; none means that the
        published level is all they see.
    :returns: The space.
    """
    return SpaceAccess(
        slug=slug,
        name=slug,
        description="",
        settings=SpaceSettings(),
        accepts_shared_runners=True,
        permissions=frozenset(permissions),
    )


def test_only_catalog_reads_include_the_published_level() -> None:
    """Ensure a public space can be read, but not decided or compared in."""
    access = CallerAccess((_space("a", READ), _space("p")))

    assert access.visibility == Visibility(
        full=frozenset({"a"}), published=frozenset({"p"})
    )
    assert access.read_visibility == Visibility(full=frozenset({"a"}))
    assert [access.can_read(slug) for slug in ("a", "p", "x")] == [
        True,
        False,
        False,
    ]


def test_only_the_review_permission_makes_a_reviewer() -> None:
    """Ensure managers don't decide, and nobody does in a hidden space."""
    spaces = (_space("r", READ, REVIEW), _space("m", READ, MANAGE), _space("p"))
    access = CallerAccess(spaces)

    assert [access.reviewer(slug).eligible for slug in "rmpx"] == [
        True,
        False,
        False,
        False,
    ]
    assert all(access.reviewer(slug).reason for slug in "rmpx")
