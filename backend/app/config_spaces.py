"""
Validation of the ``spaces`` section of ``catalog.yaml``.

A space groups source registrations. Every registration names
exactly one space (see :mod:`app.source_config`). A missing or empty
section is an error: without a space no source can be registered.
Invalid entries are reported and skipped; a duplicate id is an error
and the later entry is ignored.

Every space names the approval policy its ADRs are decided under
(``approval_policy``, an id from ``approval_policies``; see
:mod:`app.config_policies`). A missing reference, or one to an unknown
or invalid policy, is an error, but the space still exists: its
policy status is missing or invalid, so its records show
``policy_missing`` and decisions in it are refused.

Every space may grant permissions to IdP roles (``access``, see
:mod:`app.config_access`); its grants include those of the top-level
``access`` block. Without either, nobody can read it. Only its own
block can make it public (``public: true``): callers who cannot read
it then see its published records.
"""

from dataclasses import dataclass
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    ValidationError,
)

from app.config_access import Grants, parse_grants, warn_access
from app.config_policies import PolicyCatalog, PolicyConfig
from app.domain.identity import SPACE_PATTERN
from app.source_config import (
    ConfigContext,
    NonEmptyStr,
    duplicate_id_message,
    entry_location,
)
from app.validation_messages import describe_validation_error


@dataclass(frozen=True, slots=True)
class SpaceConfig:
    """
    One configured space.

    :param id: Stable space id (see :data:`SPACE_PATTERN`).
    :param title: Human-readable name.
    :param policy: The approval policy it references, or why it has
        none.
    :param grants: The roles granted each permission on it, top-level
        grants included, and whether it is public.
    """

    id: str
    title: str
    policy: PolicyConfig
    grants: Grants = Grants()


class _SpaceEntry(BaseModel):
    """A ``spaces`` entry."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: Annotated[str, StringConstraints(pattern=SPACE_PATTERN)]
    title: NonEmptyStr
    approval_policy: NonEmptyStr | None = None
    access: object = None


def _space(
    entry: _SpaceEntry,
    location: str,
    policies: PolicyCatalog,
    access: Grants,
    ctx: ConfigContext,
) -> SpaceConfig:
    """
    Build a space and report a policy or grants it cannot use.

    :param entry: Validated entry.
    :param location: Where in the file.
    :param policies: The parsed approval policies.
    :param access: The top-level grants, which apply to it too.
    :param ctx: Parse context.
    :returns: The space.
    """
    policy = policies.resolve(entry.approval_policy)
    if policy.policy is None:
        message = policy.message or "no approval policy"
        ctx.error(location, message, space=entry.id)
    where = f"{location}.access"
    grants = access.union(
        parse_grants(entry.access, where, ctx, space=entry.id)
    )
    warn_access(entry.id, where, grants, policy.policy, ctx)
    return SpaceConfig(
        id=entry.id, title=entry.title, policy=policy, grants=grants
    )


def parse_spaces(
    raw: object,
    ctx: ConfigContext,
    policies: PolicyCatalog,
    access: Grants,
) -> tuple[SpaceConfig, ...]:
    """
    Validate the ``spaces`` section.

    :param raw: Raw section value.
    :param ctx: Parse context.
    :param policies: The parsed approval policies, to resolve each
        space's ``approval_policy``.
    :param access: The top-level grants, which apply to every
        space.
    :returns: The valid spaces in file order.
    """
    if not raw:
        ctx.error(
            "spaces",
            "no spaces are configured; no source can be registered",
        )
        return ()
    if not isinstance(raw, list):
        ctx.error("spaces", "must be a list of spaces")
        return ()
    result: list[SpaceConfig] = []
    for position, item in enumerate(raw):
        try:
            entry = _SpaceEntry.model_validate(item)
        except ValidationError as exc:
            ctx.error(
                entry_location("spaces", position),
                f"invalid, it is ignored: {describe_validation_error(exc)}",
            )
            continue
        location = entry_location("spaces", position, entry.id)
        if any(ns.id == entry.id for ns in result):
            message = duplicate_id_message(entry.id)
            ctx.error(location, message, space=entry.id)
            continue
        result.append(_space(entry, location, policies, access, ctx))
    return tuple(result)
