"""
What a caller may see and do, per space.

Permissions belong to people and roles of a space and are stored by the
``purveyor`` library: :data:`~Permission.READ`, :data:`~Permission.REVIEW`
and :data:`~Permission.MANAGE`. Whoever reviews or manages a space reads
it; managing alone doesn't let anybody review. A space can be open to more
readers through its :class:`~app.domain.space_settings.SpaceVisibility`:
everybody signed in reads a ``signed_in`` space, and a ``public`` one is
visible at the published level to every caller who cannot read it,
anonymous callers included (ADR 0028). Running the instance gives no
access to the content of any space.

:class:`CallerAccess` holds all this for one request and is the only place
that turns it into the :class:`~app.domain.visibility.Visibility` a user
request passes to the storage reads (:mod:`app.storage.port`), so the
permissions are enforced at the one access choke point:

- :attr:`~CallerAccess.visibility`: every read of records, candidates,
  decisions, errata, facets, sources and Not indexed entries; it is the
  only one that includes the published level;
- :attr:`~CallerAccess.read_visibility`: finding the record to decide
  and its decisions, and reading the record to diff, its rows and its
  decisions.

Read services take one of these, never a :class:`CallerAccess`, and
never build a visibility themselves; only system callers use
:meth:`Visibility.internal <app.domain.visibility.Visibility.internal>`.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property

from purveyor.spaces.service import MANAGE

from app.domain.approval import NO_READ_REASON, Policy
from app.domain.space_settings import SpaceSettings, SpaceVisibility
from app.domain.visibility import Visibility

__all__ = [
    "CallerAccess",
    "Permission",
    "ReviewerEligibility",
    "SpaceAccess",
    "space_access",
]


class Permission(StrEnum):
    """What a person or role may do in a space."""

    READ = "read"
    REVIEW = "review"
    MANAGE = MANAGE


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewerEligibility:
    """
    Whether a caller may record approval decisions in a space, and why.

    :param eligible: ``True`` if the caller may decide there.
    :param reason: Readable explanation (no secrets).
    """

    eligible: bool
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SpaceAccess:
    """
    One space as the caller sees it.

    :param slug: Short name.
    :param name: Display name.
    :param description: What the space is for.
    :param settings: Its settings.
    :param accepts_shared_runners: Whether shared runners read its
        sources.
    :param permissions: What the caller may do in it; empty for a public
        space the caller sees only at the published level.
    """

    slug: str
    name: str
    description: str
    settings: SpaceSettings
    accepts_shared_runners: bool
    permissions: frozenset[Permission]

    def reviewer(self) -> ReviewerEligibility:
        """
        Tell whether the caller, if a person, may decide in this space.

        Agents and visitors never decide, whatever this says.

        :returns: Eligibility with a reason.
        """
        if Permission.READ not in self.permissions:
            return ReviewerEligibility(eligible=False, reason=NO_READ_REASON)
        if Permission.REVIEW not in self.permissions:
            return ReviewerEligibility(
                eligible=False,
                reason="you don't have the permission to review in this space",
            )
        return ReviewerEligibility(
            eligible=True, reason="you may review in this space"
        )


def space_access(
    held: Collection[str], settings: SpaceSettings, *, signed_in: bool
) -> frozenset[Permission] | None:
    """
    Work out what a caller may do in a space.

    :param held: The permissions the space gives the caller.
    :param settings: The settings of the space.
    :param signed_in: Whether the caller is signed in.
    :returns: The permissions, empty at the published level; ``None`` if
        the caller must not learn that the space exists.
    """
    permissions = frozenset(map(Permission, held))
    open_to_all = settings.visibility is SpaceVisibility.SIGNED_IN
    if permissions or (signed_in and open_to_all):
        return permissions | {Permission.READ}
    if settings.visibility is SpaceVisibility.PUBLIC:
        return frozenset()
    return None


@dataclass(frozen=True)
class CallerAccess:
    """
    The spaces a caller sees.

    :param spaces: The visible spaces, ordered by short name.
    :param existing: The short names of all spaces, for telling a link
        into an unknown space (never shown as such).
    """

    spaces: tuple[SpaceAccess, ...] = ()
    existing: frozenset[str] = field(default=frozenset(), repr=False)

    def _with(self, permission: Permission) -> frozenset[str]:
        """
        List the spaces the caller holds a permission in.

        :param permission: The permission.
        :returns: Their short names.
        """
        return frozenset(
            s.slug for s in self.spaces if permission in s.permissions
        )

    @cached_property
    def read(self) -> frozenset[str]:
        """
        The spaces the caller reads fully.

        :returns: Their short names.
        """
        return self._with(Permission.READ)

    @cached_property
    def review(self) -> frozenset[str]:
        """
        The spaces the caller may decide in.

        :returns: Their short names.
        """
        return self._with(Permission.REVIEW)

    @cached_property
    def manage(self) -> frozenset[str]:
        """
        The spaces the caller manages.

        :returns: Their short names.
        """
        return self._with(Permission.MANAGE)

    @cached_property
    def visibility(self) -> Visibility:
        """
        The visibility the caller reads the catalog with.

        :returns: Full visibility of the readable spaces and published
            visibility of the other public ones.
        """
        published = frozenset(s.slug for s in self.spaces) - self.read
        return Visibility(full=self.read, published=published)

    @property
    def read_visibility(self) -> Visibility:
        """
        The visibility the caller decides and compares with.

        Both need ``read`` on the space (ADR 0028), so this stays full
        visibility of the readable spaces even where :attr:`visibility`
        also shows published rows of other ones.

        :returns: Full visibility of the readable spaces.
        """
        return Visibility(full=self.read)

    def can_read(self, space: str) -> bool:
        """
        Tell whether the caller may read a space.

        :param space: Short name of the space.
        :returns: ``True`` with ``read`` on it.
        """
        return space in self.read

    @cached_property
    def policies(self) -> Mapping[str, Policy]:
        """
        The approval policies of the visible spaces.

        :returns: Policy by short name.
        """
        return {s.slug: s.settings.policy for s in self.spaces}

    def space(self, slug: str) -> SpaceAccess | None:
        """
        Find a visible space.

        :param slug: Short name of the space.
        :returns: The space; ``None`` for a hidden or unknown one.
        """
        return next((s for s in self.spaces if s.slug == slug), None)

    def policy(self, space: str) -> Policy:
        """
        Read the approval policy of a space.

        :param space: Short name of the space.
        :returns: Its policy; the default for a space the caller can't
            see, where no record is found to apply it to.
        """
        return self.policies.get(space, Policy())

    def reviewer(self, space: str) -> ReviewerEligibility:
        """
        Tell whether the caller, if a person, may decide in a space.

        :param space: Short name of the space.
        :returns: Eligibility with a reason.
        """
        found = self.space(space)
        if found is None:
            return ReviewerEligibility(eligible=False, reason=NO_READ_REASON)
        return found.reviewer()
