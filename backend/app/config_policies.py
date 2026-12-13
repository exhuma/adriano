"""
Validation of the ``approval_policies`` section of ``catalog.yaml``.

Approval policies are declared once, in a top-level list. Every
namespace names the policy its ADRs are decided under
(``namespaces[].approval_policy``, see :mod:`app.config_namespaces`);
several namespaces may share one. There is no default policy:

- A missing or empty section is an error. An invalid entry is an error;
  the namespaces that name it get :attr:`PolicyStatus.INVALID`. A
  duplicate id is an error and the later entry is ignored.
- A namespace without ``approval_policy``, or naming a policy that is
  not configured, gets :attr:`PolicyStatus.MISSING`. Neither status is
  ever treated as "approval not required": the namespace's records
  show ``policy_missing`` and decisions are refused.
- A required policy without reviewers, and a policy no namespace uses,
  are warnings.

Public API: :class:`PolicyConfig`, :class:`PolicyCatalog`,
:func:`parse_policies`, :func:`warn_unused_policies`.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)

from app.domain.approval import Policy, PolicyStatus
from app.source_config import ConfigContext, NonEmptyStr
from app.validation_messages import describe_validation_error

__all__ = [
    "PolicyCatalog",
    "PolicyConfig",
    "parse_policies",
    "warn_unused_policies",
]

type _Principal = Annotated[str, StringConstraints(pattern=r"^[^|]+\|[^|]+$")]

_SECTION = "approval_policies"
_REFUSED = "every record needs approval and decisions are refused"


@dataclass(frozen=True, slots=True)
class PolicyConfig:
    """
    The approval policy of one namespace, or why there is none.

    :param status: Configured, missing or invalid.
    :param policy: The policy when configured.
    :param message: Why it is missing or invalid.
    """

    status: PolicyStatus
    policy: Policy | None = None
    message: str | None = None


@dataclass(frozen=True, slots=True)
class PolicyCatalog:
    """
    The parsed ``approval_policies`` entries.

    :param policies: Valid policies by id, in file order.
    :param invalid: Why each invalid entry with a usable id is invalid,
        by id.
    :param locations: Where each valid policy is declared, by id.
    """

    policies: Mapping[str, Policy] = field(default_factory=dict)
    invalid: Mapping[str, str] = field(default_factory=dict)
    locations: Mapping[str, str] = field(default_factory=dict)

    def resolve(self, reference: str | None) -> PolicyConfig:
        """
        Resolve a namespace's ``approval_policy`` reference.

        :param reference: The configured policy id, or ``None``.
        :returns: The policy, or a missing/invalid status with a message.
        """
        if reference is None:
            return PolicyConfig(
                PolicyStatus.MISSING,
                message=f"no approval_policy is set; {_REFUSED}",
            )
        policy = self.policies.get(reference)
        if policy is not None:
            return PolicyConfig(PolicyStatus.CONFIGURED, policy)
        reason = self.invalid.get(reference)
        if reason is not None:
            return PolicyConfig(
                PolicyStatus.INVALID,
                message=f"approval policy {reference!r} is invalid "
                f"({reason}); {_REFUSED}",
            )
        return PolicyConfig(
            PolicyStatus.MISSING,
            message=f"approval policy {reference!r} is not configured; "
            f"{_REFUSED}",
        )


class _Reviewers(BaseModel):
    """``approval_policies[].reviewers``."""

    model_config = ConfigDict(extra="forbid", strict=True)

    users: list[_Principal] = Field(default_factory=list)
    roles: list[NonEmptyStr] = Field(default_factory=list)


class _PolicyEntry(BaseModel):
    """An ``approval_policies`` entry."""

    model_config = ConfigDict(extra="forbid", strict=True)

    id: NonEmptyStr
    version: int = Field(ge=1)
    required: bool = True
    reviewers: _Reviewers = Field(default_factory=_Reviewers)
    allow_self_approval: bool = False

    def to_policy(self) -> Policy:
        """
        Convert to the domain policy.

        :returns: The policy.
        """
        return Policy(
            id=self.id,
            version=self.version,
            required=self.required,
            reviewer_users=frozenset(self.reviewers.users),
            reviewer_roles=frozenset(self.reviewers.roles),
            allow_self_approval=self.allow_self_approval,
        )


def _entry_id(item: object) -> str | None:
    """
    Extract a usable id from a raw entry, valid or not.

    :param item: Raw entry.
    :returns: The stripped id, or ``None``.
    """
    raw = item.get("id") if isinstance(item, dict) else None
    return raw.strip() if isinstance(raw, str) and raw.strip() else None


@dataclass(slots=True)
class _Collected:
    """Entries accepted so far while parsing the section."""

    policies: dict[str, Policy] = field(default_factory=dict)
    invalid: dict[str, str] = field(default_factory=dict)
    locations: dict[str, str] = field(default_factory=dict)

    def taken(self, policy_id: str | None) -> bool:
        """
        Tell whether an earlier entry already has this id.

        :param policy_id: The entry's id, if usable.
        :returns: ``True`` for a duplicate.
        """
        return policy_id in self.policies or policy_id in self.invalid


def _add_entry(
    item: object, position: int, collected: _Collected, ctx: ConfigContext
) -> None:
    """
    Validate one entry and record it, or report why it is ignored.

    :param item: Raw entry.
    :param position: Index in the section.
    :param collected: Entries accepted so far (updated).
    :param ctx: Parse context.
    """
    policy_id = _entry_id(item)
    location = f"{_SECTION}[{position}]"
    if policy_id is not None:
        location = f"{location} ({policy_id})"
    if collected.taken(policy_id):
        ctx.error(location, f"duplicate id {policy_id!r}; it is ignored")
        return
    try:
        entry = _PolicyEntry.model_validate(item)
    except ValidationError as exc:
        message = describe_validation_error(exc)
        ctx.error(
            location,
            f"invalid, decisions are refused in the namespaces that use "
            f"it: {message}",
        )
        if policy_id is not None:
            collected.invalid[policy_id] = message
        return
    if entry.required and not (entry.reviewers.users or entry.reviewers.roles):
        ctx.warning(location, "no reviewers: nobody can decide")
    collected.policies[entry.id] = entry.to_policy()
    collected.locations[entry.id] = location


def parse_policies(raw: object, ctx: ConfigContext) -> PolicyCatalog:
    """
    Validate the ``approval_policies`` section.

    :param raw: Raw section value.
    :param ctx: Parse context.
    :returns: The valid policies and the ids of the invalid ones.
    """
    if not raw:
        ctx.error(_SECTION, f"no approval policies are configured; {_REFUSED}")
        return PolicyCatalog()
    if not isinstance(raw, list):
        ctx.error(_SECTION, f"must be a list of approval policies; {_REFUSED}")
        return PolicyCatalog()
    collected = _Collected()
    for position, item in enumerate(raw):
        _add_entry(item, position, collected, ctx)
    return PolicyCatalog(
        policies=collected.policies,
        invalid=collected.invalid,
        locations=collected.locations,
    )


def warn_unused_policies(
    catalog: PolicyCatalog,
    used: Iterable[PolicyConfig],
    ctx: ConfigContext,
) -> None:
    """
    Warn about valid policies that no namespace uses.

    :param catalog: The parsed policies.
    :param used: The resolved policies of every namespace.
    :param ctx: Parse context.
    """
    used_ids = {config.policy.id for config in used if config.policy}
    for policy_id, location in catalog.locations.items():
        if policy_id not in used_ids:
            ctx.warning(location, "no namespace uses this policy")
