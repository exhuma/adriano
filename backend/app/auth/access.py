"""
What a caller may read, operate and decide, per namespace.

:class:`CallerAccess` holds the namespaces a caller can read and the
ones they can operate, and is the only place that turns them into the
:class:`~app.domain.visibility.Visibility` a user request passes to the
storage reads (:mod:`app.storage.port`), so the grants are enforced at
the one access choke point. Each property serves named uses only:

- :attr:`~CallerAccess.visibility`: every read of records, candidates,
  decisions, errata, facets and Not indexed entries;
- :attr:`~CallerAccess.sources_visibility`: the registration listing
  and its Not indexed counts, nothing else;
- :attr:`~CallerAccess.decide_visibility`: finding the record to decide
  and its decisions.

Read services take one of these, never a :class:`CallerAccess`, and
never build a visibility themselves; only system callers use
:meth:`Visibility.internal <app.domain.visibility.Visibility.internal>`.

Grants come from ``catalog.yaml`` (:mod:`app.config_access`): each
configured namespace grants ``read`` and ``operate`` to IdP roles,
through its own ``access`` block and the top-level one. Deny by
default: a namespace that is not configured is visible to nobody, and
without a loaded configuration nothing is granted. ``operate`` does not
imply ``read``.

Reviewing is **not** a permission: eligibility comes from the approval
policy of the namespace (:func:`app.domain.approval.is_eligible`), and
deciding needs ``read`` on the namespace as well.
:func:`reviewer_eligibility` phrases both for ``GET /api/v1/me``;
:func:`policy_eligibility` phrases the policy part alone for the
decision endpoint, whose record lookup already requires ``read``.

Public API: :class:`CallerAccess`, :class:`ReviewerEligibility`,
:func:`caller_access`, :func:`policy_eligibility`,
:func:`reviewer_eligibility`.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.catalog_config import CatalogConfig, PolicyConfig
from app.config_access import Permission
from app.domain.approval import PolicyStatus, is_eligible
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
    The namespaces a caller may read and operate.

    ``operate`` does not imply ``read``.

    :param read: Namespaces whose records the caller may read.
    :param operate: Namespaces whose registrations the caller may poll
        and whose errors the caller may see.
    """

    read: frozenset[str] = frozenset()
    operate: frozenset[str] = frozenset()

    @property
    def visibility(self) -> Visibility:
        """
        The visibility the caller reads the catalog with.

        Used for every read of records, candidates, decisions, errata,
        facets and Not indexed entries.

        :returns: Full visibility of the readable namespaces.
        """
        return Visibility(full=self.read)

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
    def namespaces(self) -> frozenset[str]:
        """
        List the namespaces the caller has any grant on.

        :returns: The readable and the operated namespaces.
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


def caller_access(
    config: CatalogConfig | None, roles: Iterable[str]
) -> CallerAccess:
    """
    Collect what a caller's roles grant, per configured namespace.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (grants nothing).
    :param roles: Role names from the verified token.
    :returns: The caller's access.
    """
    if config is None:
        return CallerAccess()
    held = frozenset(roles)
    read: set[str] = set()
    operate: set[str] = set()
    for namespace in config.namespaces:
        granted = namespace.grants.permissions_for(held)
        if Permission.READ in granted:
            read.add(namespace.id)
        if Permission.OPERATE in granted:
            operate.add(namespace.id)
    return CallerAccess(read=frozenset(read), operate=frozenset(operate))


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
    *,
    issuer: str,
    subject: str,
    roles: Iterable[str],
) -> ReviewerEligibility:
    """
    Evaluate whether a caller may decide in a namespace.

    Needs ``read`` on the namespace and eligibility under its approval
    policy.

    :param config: The loaded configuration, or ``None`` when none was
        loaded (nobody is eligible).
    :param namespace: Namespace id.
    :param issuer: Caller's verified token issuer.
    :param subject: Caller's verified token subject.
    :param roles: Caller's verified roles.
    :returns: Eligibility with a reason.
    """
    held = frozenset(roles)
    if not caller_access(config, held).can_read(namespace):
        return ReviewerEligibility(
            False,
            "no read access to this namespace; deciding needs read",
        )
    policy = config.policy_config_for(namespace) if config else None
    return policy_eligibility(
        policy, issuer=issuer, subject=subject, roles=held
    )
