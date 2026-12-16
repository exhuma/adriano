"""
Validation of the ``namespaces`` section of ``catalog.yaml``.

A namespace groups source registrations. Every registration names
exactly one namespace (see :mod:`app.source_config`). A missing or empty
section is an error: without a namespace no source can be registered.
Invalid entries are reported and skipped; a duplicate id is an error
and the later entry is ignored.

Every namespace names the approval policy its ADRs are decided under
(``approval_policy``, an id from ``approval_policies``; see
:mod:`app.config_policies`). A missing reference, or one to an unknown
or invalid policy, is an error, but the namespace still exists: its
policy status is missing or invalid, so its records show
``policy_missing`` and decisions in it are refused.

Every namespace may grant permissions to IdP roles (``access``, see
:mod:`app.config_access`); its grants include those of the top-level
``access`` block. Without either, nobody can read it. Only its own
block can make it public (``public: true``): callers who cannot read
it then see its published records.

Public API: :class:`NamespaceConfig`, :func:`parse_namespaces`.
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
from app.domain.identity import NAMESPACE_PATTERN
from app.source_config import (
    ConfigContext,
    NonEmptyStr,
    duplicate_id_message,
    entry_location,
)
from app.validation_messages import describe_validation_error


@dataclass(frozen=True, slots=True)
class NamespaceConfig:
    """
    One configured namespace.

    :param id: Stable namespace id (see :data:`NAMESPACE_PATTERN`).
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


class _NamespaceEntry(BaseModel):
    """A ``namespaces`` entry."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: Annotated[str, StringConstraints(pattern=NAMESPACE_PATTERN)]
    title: NonEmptyStr
    approval_policy: NonEmptyStr | None = None
    access: object = None


def _namespace(
    entry: _NamespaceEntry,
    location: str,
    policies: PolicyCatalog,
    access: Grants,
    ctx: ConfigContext,
) -> NamespaceConfig:
    """
    Build a namespace and report a policy or grants it cannot use.

    :param entry: Validated entry.
    :param location: Where in the file.
    :param policies: The parsed approval policies.
    :param access: The top-level grants, which apply to it too.
    :param ctx: Parse context.
    :returns: The namespace.
    """
    policy = policies.resolve(entry.approval_policy)
    if policy.policy is None:
        message = policy.message or "no approval policy"
        ctx.error(location, message, namespace=entry.id)
    where = f"{location}.access"
    grants = access.union(
        parse_grants(entry.access, where, ctx, namespace=entry.id)
    )
    warn_access(entry.id, where, grants, policy.policy, ctx)
    return NamespaceConfig(
        id=entry.id, title=entry.title, policy=policy, grants=grants
    )


def parse_namespaces(
    raw: object,
    ctx: ConfigContext,
    policies: PolicyCatalog,
    access: Grants,
) -> tuple[NamespaceConfig, ...]:
    """
    Validate the ``namespaces`` section.

    :param raw: Raw section value.
    :param ctx: Parse context.
    :param policies: The parsed approval policies, to resolve each
        namespace's ``approval_policy``.
    :param access: The top-level grants, which apply to every
        namespace.
    :returns: The valid namespaces in file order.
    """
    if not raw:
        ctx.error(
            "namespaces",
            "no namespaces are configured; no source can be registered",
        )
        return ()
    if not isinstance(raw, list):
        ctx.error("namespaces", "must be a list of namespaces")
        return ()
    result: list[NamespaceConfig] = []
    for position, item in enumerate(raw):
        try:
            entry = _NamespaceEntry.model_validate(item)
        except ValidationError as exc:
            ctx.error(
                entry_location("namespaces", position),
                f"invalid, it is ignored: {describe_validation_error(exc)}",
            )
            continue
        location = entry_location("namespaces", position, entry.id)
        if any(ns.id == entry.id for ns in result):
            message = duplicate_id_message(entry.id)
            ctx.error(location, message, namespace=entry.id)
            continue
        result.append(_namespace(entry, location, policies, access, ctx))
    return tuple(result)
