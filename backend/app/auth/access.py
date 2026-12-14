"""
What a caller may read, operate and decide, per namespace.

:class:`CallerAccess` holds the namespaces a caller can read, the ones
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
- :attr:`~CallerAccess.decide_visibility`: finding the record to decide
  and its decisions;
- :attr:`~CallerAccess.compare_visibility`: reading the record to diff,
  its rows and its decisions. :meth:`~CallerAccess.can_compare` asks
  the same rule for one namespace, for the diff route's guard. It holds
  exactly where :attr:`~CallerAccess.visibility` reads a namespace
  fully, so the record detail derives its ``diff_available`` from that
  level.

Read services take one of these, never a :class:`CallerAccess`, and
never build a visibility themselves; only system callers use
:meth:`Visibility.internal <app.domain.visibility.Visibility.internal>`.

Grants come from ``catalog.yaml`` (:mod:`app.config_access`): each
configured namespace grants ``read`` and ``operate`` to IdP roles,
through its own ``access`` block and the top-level one. Deny by
default: a namespace that is not configured is visible to nobody, and
without a loaded configuration nothing is granted. ``operate`` does not
imply ``read``. Every signed-in caller holds the pseudo-role
:data:`~app.config_access.SIGNED_IN_ROLE`; an anonymous caller holds no
role at all. A public namespace (``public: true``) is visible at the
published level to every caller who cannot read it, anonymous callers
included (ADR 0028).

Reviewing is **not** a permission: eligibility comes from the approval
policy of the namespace (:func:`app.domain.approval.is_eligible`), and
deciding needs a session and ``read`` on the namespace as well.
:func:`reviewer_eligibility` phrases all three for ``GET /api/v1/me``;
:func:`policy_eligibility` phrases the policy part alone for the
decision endpoint, whose record lookup already requires ``read``.

Public API: :class:`CallerAccess`, :class:`ReviewerEligibility`,
:func:`caller_access`, :func:`policy_eligibility`,
:func:`reviewer_eligibility`.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.auth.claims import Principal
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
    The namespaces a caller may read and operate, and the public ones.

    ``operate`` does not imply ``read``.

    :param read: Namespaces whose records the caller may read.
    :param operate: Namespaces whose registrations the caller may poll
        and whose errors the caller may see.
    :param published: Public namespaces the caller cannot read: only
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

        :returns: Full visibility of the readable namespaces and
            published visibility of the other public ones.
        """
        return Visibility(full=self.read, published=self.published)

    @property
    def sources_visibility(self) -> Visibility:
        """
        The visibility the caller lists source registrations with.

        Used only to list registrations and count their Not indexed
        entries (``GET /api/v1/sources``): the operator of a namespace
        sees its operational health without reading it. Never use it
        for records, decisions or the Not indexed entries themselves;
        those need :attr:`visibility`.

        :returns: Full visibility of the namespaces the caller reads or
            operates.
        """
        return Visibility(full=self.namespaces)

    @property
    def decide_visibility(self) -> Visibility:
        """
        The visibility the caller decides with.

        Used only to find the record to decide and its decisions.
        Deciding always needs ``read`` on the namespace, so this stays
        full visibility of the readable namespaces even where
        :attr:`visibility` also shows published rows of other ones.

        :returns: Full visibility of the readable namespaces.
        """
        return Visibility(full=self.read)

    @property
    def compare_visibility(self) -> Visibility:
        """
        The visibility the caller compares revisions with.

        Used only to read the record to diff, its rows and its
        decisions. A diff shows candidate content and the snapshots
        behind every decision, which the published level never reveals,
        so comparing needs ``read`` on the namespace (ADR 0028) and this
        stays full visibility of the readable namespaces.

        :returns: Full visibility of the readable namespaces.
        """
        return Visibility(full=self.read)

    def can_compare(self, namespace: str) -> bool:
        """
        Tell whether the caller may compare revisions in a namespace.

        :param namespace: Namespace id.
        :returns: ``True`` when :attr:`compare_visibility` shows it
            fully.
        """
        return self.compare_visibility.reads_fully(namespace)

    @property
    def namespaces(self) -> frozenset[str]:
        """
        List the namespaces the caller has any grant on.

        :returns: The readable and the operated namespaces (not
            :attr:`published`).
        """
        return self.read | self.operate

    def can_read(self, namespace: str) -> bool:
        """
        Tell whether the caller may read a namespace.

        :param namespace: Namespace id.
        :returns: ``True`` with a ``read`` grant on it.
        """
        return namespace in self.read

    def can_operate(self, namespace: str) -> bool:
        """
        Tell whether the caller may operate a namespace.

        :param namespace: Namespace id.
        :returns: ``True`` with an ``operate`` grant on it.
        """
        return namespace in self.operate

    def permissions_on(self, namespace: str) -> tuple[Permission, ...]:
        """
        List the caller's permissions on a namespace.

        :param namespace: Namespace id.
        :returns: The permissions, sorted.
        """
        held = (
            (Permission.READ, self.can_read(namespace)),
            (Permission.OPERATE, self.can_operate(namespace)),
        )
        return tuple(sorted(p for p, granted in held if granted))

    def holds_anywhere(self, permission: Permission) -> bool:
        """
        Tell whether the caller holds a permission on some namespace.

        :param permission: The permission.
        :returns: ``True`` if at least one namespace grants it.
        """
        granted = self.read if permission is Permission.READ else self.operate
        return bool(granted)


def _held_roles(roles: Iterable[str], *, signed_in: bool) -> frozenset[str]:
    """
    Add the pseudo-role of signed-in callers to their roles.

    :param roles: Role names from the verified token.
    :param signed_in: Whether the caller has a session.
    :returns: The roles, with :data:`~app.config_access.SIGNED_IN_ROLE`
        exactly when the caller is signed in.
    """
    held = frozenset(roles) - {SIGNED_IN_ROLE}
    return held | {SIGNED_IN_ROLE} if signed_in else held


def caller_access(
    config: CatalogConfig | None, roles: Iterable[str], *, signed_in: bool
) -> CallerAccess:
    """
    Collect what a caller's roles grant, per configured namespace.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (grants nothing).
    :param roles: Role names from the verified token (none for an
        anonymous caller).
    :param signed_in: Whether the caller has a session; only then does
        :data:`~app.config_access.SIGNED_IN_ROLE` match.
    :returns: The caller's access; the public namespaces the caller
        cannot read are visible at the published level.
    """
    if config is None:
        return CallerAccess()
    held = _held_roles(roles, signed_in=signed_in)
    read: set[str] = set()
    operate: set[str] = set()
    public: set[str] = set()
    for namespace in config.namespaces:
        granted = namespace.grants.permissions_for(held)
        if Permission.READ in granted:
            read.add(namespace.id)
        if Permission.OPERATE in granted:
            operate.add(namespace.id)
        if namespace.grants.public:
            public.add(namespace.id)
    return CallerAccess(
        read=frozenset(read),
        operate=frozenset(operate),
        published=frozenset(public - read),
    )


@dataclass(frozen=True, slots=True)
class ReviewerEligibility:
    """
    Whether a caller may record approval decisions in a namespace, and why.

    :param eligible: ``True`` if the caller may decide there.
    :param reason: Readable explanation (no secrets).
    """

    eligible: bool
    reason: str


def policy_eligibility(
    policy: PolicyConfig | None,
    *,
    issuer: str,
    subject: str,
    roles: Iterable[str],
) -> ReviewerEligibility:
    """
    Evaluate eligibility under a namespace's approval policy alone.

    The caller's ``read`` grant is not checked here; see
    :func:`reviewer_eligibility`.

    :param policy: The namespace's policy status, or ``None`` when no
        configuration was loaded.
    :param issuer: Caller's verified token issuer.
    :param subject: Caller's verified token subject.
    :param roles: Caller's verified roles.
    :returns: Eligibility with a reason.
    """
    if policy is None or policy.policy is None:
        status = PolicyStatus.MISSING if policy is None else policy.status
        return ReviewerEligibility(
            False,
            f"the approval policy of this namespace is {status}; nobody "
            "can record decisions",
        )
    if is_eligible(policy.policy, issuer, subject, roles):
        return ReviewerEligibility(
            True, "listed as a reviewer by this namespace's approval policy"
        )
    return ReviewerEligibility(
        False,
        "not a reviewer: this namespace's approval policy lists neither "
        "this user nor any of their roles",
    )


def reviewer_eligibility(
    config: CatalogConfig | None,
    namespace: str,
    principal: Principal | None,
    access: CallerAccess,
) -> ReviewerEligibility:
    """
    Evaluate whether a caller may decide in a namespace.

    Needs a signed-in caller, ``read`` on the namespace and eligibility
    under its approval policy, checked in this order.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (nobody is eligible).
    :param namespace: Namespace id.
    :param principal: The caller; ``None`` when anonymous.
    :param access: What the caller may read.
    :returns: Eligibility with a reason.
    """
    if principal is None:
        return ReviewerEligibility(False, NOT_SIGNED_IN_REASON)
    if not access.can_read(namespace):
        return ReviewerEligibility(False, NO_READ_REASON)
    policy = config.policy_config_for(namespace) if config else None
    return policy_eligibility(
        policy,
        issuer=principal.issuer,
        subject=principal.subject,
        roles=principal.roles,
    )
