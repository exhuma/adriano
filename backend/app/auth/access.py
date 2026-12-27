"""
What a caller may read, operate and decide, per space.

:class:`CallerAccess` holds the spaces a caller can read, the ones
they can operate and the public ones they see at the published level,
and is the only place that turns them into the
:class:`~app.domain.visibility.Visibility` a user request passes to the
storage reads (:mod:`app.storage.port`), so the grants are enforced at
the one access choke point. Each property serves named uses only:

- :attr:`~CallerAccess.visibility`: every read of records, candidates,
  decisions, errata, facets and Not indexed entries; the only one that
  includes the published level;
- :attr:`~CallerAccess.sources_visibility`: the registration listing
  and its Not indexed counts, nothing else;
- :attr:`~CallerAccess.read_visibility`: finding the record to decide
  and its decisions, and reading the record to diff, its rows and its
  decisions. :meth:`~CallerAccess.can_read` asks the same rule for one
  space, for the diff route's guard. It holds exactly where
  :attr:`~CallerAccess.visibility` reads a space fully, so the
  record detail derives its ``diff_available`` from that level.

Read services take one of these, never a :class:`CallerAccess`, and
never build a visibility themselves; only system callers use
:meth:`Visibility.internal <app.domain.visibility.Visibility.internal>`.

Grants come from ``catalog.yaml`` (:mod:`app.config_access`): each
configured space grants ``read`` and ``operate`` to IdP roles,
through its own ``access`` block and the top-level one. Deny by
default: a space that is not configured is visible to nobody, and
without a loaded configuration nothing is granted. ``operate`` does not
imply ``read``. Every signed-in caller holds the pseudo-role
:data:`~app.config_access.SIGNED_IN_ROLE`; an anonymous caller holds no
role at all. A public space (``public: true``) is visible at the
published level to every caller who cannot read it, anonymous callers
included (ADR 0028).

Reviewing is **not** a permission: eligibility comes from the approval
policy of the space (:func:`app.domain.approval.is_eligible`), and
deciding needs a session and ``read`` on the space as well.
:func:`reviewer_eligibility` phrases all three for ``GET /api/v1/me``;
:func:`policy_eligibility` phrases the policy part alone for the
decision endpoint, whose record lookup already requires ``read``.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from turnstile.identity import Principal

from app.catalog_config import CatalogConfig, PolicyConfig
from app.config_access import SIGNED_IN_ROLE, Permission
from app.domain.approval import (
    NO_READ_REASON,
    NOT_SIGNED_IN_REASON,
    PolicyStatus,
    is_eligible,
)
from app.domain.visibility import Visibility

__all__ = [
    "CallerAccess",
    "ReviewerEligibility",
    "caller_access",
    "policy_eligibility",
    "reviewer_eligibility",
]


@dataclass(frozen=True, slots=True)
class CallerAccess:
    """
    The spaces a caller may read and operate, and the public ones.

    ``operate`` does not imply ``read``.

    :param read: Spaces whose records the caller may read.
    :param operate: Spaces whose registrations the caller may poll
        and whose errors the caller may see.
    :param published: Public spaces the caller cannot read: only
        their published records are visible.
    """

    read: frozenset[str] = frozenset()
    operate: frozenset[str] = frozenset()
    published: frozenset[str] = frozenset()

    @property
    def visibility(self) -> Visibility:
        """
        The visibility the caller reads the catalog with.

        Used for every read of records, candidates, decisions, errata,
        facets and Not indexed entries.

        :returns: Full visibility of the readable spaces and
            published visibility of the other public ones.
        """
        return Visibility(full=self.read, published=self.published)

    @property
    def sources_visibility(self) -> Visibility:
        """
        The visibility the caller lists source registrations with.

        Used only to list registrations and count their Not indexed
        entries (``GET /api/v1/sources``): the operator of a space
        sees its operational health without reading it. Never use it
        for records, decisions or the Not indexed entries themselves;
        those need :attr:`visibility`.

        :returns: Full visibility of the spaces the caller reads or
            operates.
        """
        return Visibility(full=self.spaces)

    @property
    def read_visibility(self) -> Visibility:
        """
        The visibility the caller decides and compares with.

        Used to find the record to decide and its decisions, and to read
        the record to diff, its rows and its decisions. Both need
        ``read`` on the space (ADR 0028), so this stays full
        visibility of the readable spaces even where
        :attr:`visibility` also shows published rows of other ones.

        :returns: Full visibility of the readable spaces.
        """
        return Visibility(full=self.read)

    @property
    def spaces(self) -> frozenset[str]:
        """
        List the spaces the caller has any grant on.

        :returns: The readable and the operated spaces (not
            :attr:`published`).
        """
        return self.read | self.operate

    def can_read(self, space: str) -> bool:
        """
        Tell whether the caller may read a space.

        :param space: Space id.
        :returns: ``True`` with a ``read`` grant on it.
        """
        return space in self.read

    def can_operate(self, space: str) -> bool:
        """
        Tell whether the caller may operate a space.

        :param space: Space id.
        :returns: ``True`` with an ``operate`` grant on it.
        """
        return space in self.operate

    def permissions_on(self, space: str) -> tuple[Permission, ...]:
        """
        List the caller's permissions on a space.

        :param space: Space id.
        :returns: The permissions, sorted.
        """
        held = (
            (Permission.READ, self.can_read(space)),
            (Permission.OPERATE, self.can_operate(space)),
        )
        return tuple(sorted(p for p, granted in held if granted))

    def holds_anywhere(self, permission: Permission) -> bool:
        """
        Tell whether the caller holds a permission on some space.

        :param permission: The permission.
        :returns: ``True`` if at least one space grants it.
        """
        granted = self.read if permission is Permission.READ else self.operate
        return bool(granted)


def _held_roles(roles: Iterable[str], *, signed_in: bool) -> frozenset[str]:
    """
    Add the pseudo-role of signed-in callers to their roles.

    :param roles: Role names from the verified token.
    :param signed_in: Whether the caller is signed in.
    :returns: The roles, with :data:`~app.config_access.SIGNED_IN_ROLE`
        exactly when the caller is signed in.
    """
    held = frozenset(roles) - {SIGNED_IN_ROLE}
    return held | {SIGNED_IN_ROLE} if signed_in else held


def caller_access(
    config: CatalogConfig | None, roles: Iterable[str], *, signed_in: bool
) -> CallerAccess:
    """
    Collect what a caller's roles grant, per configured space.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (grants nothing).
    :param roles: Role names from the verified token (none for an
        anonymous caller).
    :param signed_in: Whether the caller is signed in; only then does
        :data:`~app.config_access.SIGNED_IN_ROLE` match.
    :returns: The caller's access; the public spaces the caller
        cannot read are visible at the published level.
    """
    if config is None:
        return CallerAccess()
    held = _held_roles(roles, signed_in=signed_in)
    read: set[str] = set()
    operate: set[str] = set()
    public: set[str] = set()
    for space in config.spaces:
        granted = space.grants.permissions_for(held)
        if Permission.READ in granted:
            read.add(space.id)
        if Permission.OPERATE in granted:
            operate.add(space.id)
        if space.grants.public:
            public.add(space.id)
    return CallerAccess(
        read=frozenset(read),
        operate=frozenset(operate),
        published=frozenset(public - read),
    )


@dataclass(frozen=True, slots=True)
class ReviewerEligibility:
    """
    Whether a caller may record approval decisions in a space, and why.

    :param eligible: ``True`` if the caller may decide there.
    :param reason: Readable explanation (no secrets).
    """

    eligible: bool
    reason: str


def policy_eligibility(
    policy: PolicyConfig | None, roles: Iterable[str]
) -> ReviewerEligibility:
    """
    Evaluate eligibility under a space's approval policy alone.

    The caller's ``read`` grant is not checked here; see
    :func:`reviewer_eligibility`.

    :param policy: The space's policy status, or ``None`` when no
        configuration was loaded.
    :param roles: Caller's verified roles.
    :returns: Eligibility with a reason.
    """
    if policy is None or policy.policy is None:
        status = PolicyStatus.MISSING if policy is None else policy.status
        return ReviewerEligibility(
            False,
            f"the approval policy of this space is {status}; nobody "
            "can record decisions",
        )
    if is_eligible(policy.policy, roles):
        return ReviewerEligibility(
            True, "listed as a reviewer by this space's approval policy"
        )
    return ReviewerEligibility(
        False,
        "not a reviewer: this space's approval policy lists none of your roles",
    )


def reviewer_eligibility(
    config: CatalogConfig | None,
    space: str,
    principal: Principal | None,
    access: CallerAccess,
) -> ReviewerEligibility:
    """
    Evaluate whether a caller may decide in a space.

    Needs a signed-in caller, ``read`` on the space and eligibility
    under its approval policy, checked in this order.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (nobody is eligible).
    :param space: Space id.
    :param principal: The person who would decide; ``None`` when
        nobody is signed in in person.
    :param access: What the caller may read.
    :returns: Eligibility with a reason.
    """
    if principal is None:
        return ReviewerEligibility(False, NOT_SIGNED_IN_REASON)
    if not access.can_read(space):
        return ReviewerEligibility(False, NO_READ_REASON)
    policy = config.policy_config_for(space) if config else None
    return policy_eligibility(policy, principal.roles)
