"""
Validation of the access grants of ``catalog.yaml``.

A grant is a list of IdP role names per permission (``read``,
``operate``), in an ``access`` block:

- the top-level ``access`` block applies to every configured namespace
  (for administrators);
- ``namespaces[].access`` applies to that namespace only.

A namespace's grants are both blocks together. Deny by default: a
missing block grants nothing, and an invalid block is an error and
grants nothing. ``operate`` does not imply ``read``. Reviewing is not a
permission; it comes from the namespace's approval policy (see
:mod:`app.config_policies`), and deciding needs ``read`` as well.

The pseudo-role :data:`SIGNED_IN_ROLE` (``adriano:signed-in``) in a
``read`` or ``operate`` list stands for every signed-in user; it never
matches an anonymous caller (see :func:`app.auth.access.caller_access`).
In ``operate`` it is a warning: every signed-in user could then poll
the sources and see their errors.

``public: true`` in a namespace's own block makes the namespace public:
callers who cannot read it see its published records (ADR 0028). In
the top-level block ``public`` is an error and is ignored, so one line
cannot open every namespace.

The former top-level ``rbac`` section is an error that names its
replacement (see :mod:`app.catalog_config`); it is ignored.

Warnings, reported per namespace by :func:`warn_access`: a namespace
no role can read, and a reviewer role of the namespace's policy that
cannot read it. Reviewer *users* cannot be checked: their roles are
only known at sign-in.

Public API: :data:`SIGNED_IN_ROLE`, :class:`Permission`,
:class:`Grants`, :func:`parse_grants`, :func:`warn_access`.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, ValidationError

from app.domain.approval import Policy
from app.source_config import ConfigContext, NonEmptyStr
from app.validation_messages import describe_validation_error

__all__ = [
    "SIGNED_IN_ROLE",
    "Grants",
    "Permission",
    "parse_grants",
    "warn_access",
]

#: The pseudo-role that grants a permission to every signed-in user.
SIGNED_IN_ROLE = "adriano:signed-in"

#: Why ``public`` is refused in the top-level ``access`` block.
_PUBLIC_PER_NAMESPACE = (
    "`public` is set per namespace, in namespaces[].access, never for "
    "every namespace; it is ignored here"
)


class Permission(StrEnum):
    """Permissions an IdP role can grant (review comes from the policy)."""

    READ = "read"
    OPERATE = "operate"


@dataclass(frozen=True, slots=True)
class Grants:
    """
    The roles granted each permission on a namespace, and its openness.

    :param read: Roles that may read the namespace's records;
        :data:`SIGNED_IN_ROLE` stands for every signed-in user.
    :param operate: Roles that may poll the namespace's registrations
        and see their errors.
    :param public: Whether callers who cannot read the namespace see
        its published records (only ever set by a namespace's own
        block).
    """

    read: frozenset[str] = frozenset()
    operate: frozenset[str] = frozenset()
    public: bool = False

    @property
    def roles(self) -> frozenset[str]:
        """
        List every role granted something.

        :returns: The ``read`` and ``operate`` roles together.
        """
        return self.read | self.operate

    def permissions_for(self, roles: Iterable[str]) -> frozenset[Permission]:
        """
        Collect the permissions a caller's roles are granted.

        :param roles: Role names from the verified token.
        :returns: The granted permissions.
        """
        held = frozenset(roles)
        granted = set()
        if not held.isdisjoint(self.read):
            granted.add(Permission.READ)
        if not held.isdisjoint(self.operate):
            granted.add(Permission.OPERATE)
        return frozenset(granted)

    def union(self, other: Grants) -> Grants:
        """
        Combine two grants.

        :param other: Further grants.
        :returns: The roles of both, per permission; public if either
            is.
        """
        return Grants(
            read=self.read | other.read,
            operate=self.operate | other.operate,
            public=self.public or other.public,
        )


class _AccessEntry(BaseModel):
    """An ``access`` block."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    read: list[NonEmptyStr] = []
    operate: list[NonEmptyStr] = []
    public: bool = False


def parse_grants(
    raw: object, location: str, ctx: ConfigContext, *, namespace: str | None
) -> Grants:
    """
    Validate one ``access`` block.

    :param raw: Raw block value (``None`` when missing).
    :param location: Where in the file, e.g. ``access`` or
        ``namespaces[0] (platform).access``.
    :param ctx: Parse context.
    :param namespace: The namespace whose block it is; ``None`` for the
        top-level block, where ``public`` is an error and is ignored.
    :returns: The grants; none when the block is missing or invalid.
    """
    if raw is None:
        return Grants()
    try:
        entry = _AccessEntry.model_validate(raw)
    except ValidationError as exc:
        ctx.error(
            location,
            "invalid, it grants nothing: " + describe_validation_error(exc),
            namespace=namespace,
        )
        return Grants()
    public = entry.public
    if namespace is None and "public" in entry.model_fields_set:
        ctx.error(location, _PUBLIC_PER_NAMESPACE)
        public = False
    if SIGNED_IN_ROLE in entry.operate:
        ctx.warning(
            location,
            f"{SIGNED_IN_ROLE} in operate lets every signed-in user poll "
            "the sources and see their errors",
            namespace=namespace,
        )
    return Grants(
        read=frozenset(entry.read),
        operate=frozenset(entry.operate),
        public=public,
    )


def warn_access(
    namespace_id: str,
    location: str,
    grants: Grants,
    policy: Policy | None,
    ctx: ConfigContext,
) -> None:
    """
    Warn about a namespace whose grants leave it unusable.

    A reviewer role needs no read grant of its own where
    :data:`SIGNED_IN_ROLE` reads the namespace.

    :param namespace_id: Namespace id.
    :param location: Where in the file the namespace's ``access``
        block is (or would be).
    :param grants: The namespace's grants, top-level ones included.
    :param policy: Its approval policy, if it has a valid one.
    :param ctx: Parse context.
    """
    if not grants.read:
        seen = (
            "only its published records are visible, to everyone"
            if grants.public
            else "its records are visible to nobody"
        )
        ctx.warning(
            location,
            f"no role can read this namespace; {seen}",
            namespace=namespace_id,
        )
    reviewer_roles = policy.reviewer_roles if policy is not None else ()
    if SIGNED_IN_ROLE in grants.read:
        reviewer_roles = ()
    for role in sorted(set(reviewer_roles) - grants.read):
        ctx.warning(
            location,
            f"role {role} reviews namespace {namespace_id} but cannot read "
            "it; deciding needs read",
            namespace=namespace_id,
        )
