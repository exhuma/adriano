"""
Validation of the ``namespaces`` section of ``catalog.yaml``.

A namespace groups source registrations. Every registration names
exactly one namespace (see :mod:`app.source_config`). A missing or empty
section is an error: without a namespace no source can be registered.
Invalid entries are reported and skipped; a duplicate id is an error
and the later entry is ignored.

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

from app.domain.identity import NAMESPACE_PATTERN
from app.source_config import ConfigContext, NonEmptyStr
from app.validation_messages import describe_validation_error


@dataclass(frozen=True, slots=True)
class NamespaceConfig:
    """
    One configured namespace.

    :param id: Stable namespace id (see :data:`NAMESPACE_PATTERN`).
    :param title: Human-readable name.
    """

    id: str
    title: str


class _NamespaceEntry(BaseModel):
    """A ``namespaces`` entry."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: Annotated[str, StringConstraints(pattern=NAMESPACE_PATTERN)]
    title: NonEmptyStr


def parse_namespaces(
    raw: object, ctx: ConfigContext
) -> tuple[NamespaceConfig, ...]:
    """
    Validate the ``namespaces`` section.

    :param raw: Raw section value.
    :param ctx: Parse context.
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
        location = f"namespaces[{position}]"
        try:
            entry = _NamespaceEntry.model_validate(item)
        except ValidationError as exc:
            ctx.error(
                location,
                f"invalid, it is ignored: {describe_validation_error(exc)}",
            )
            continue
        if any(ns.id == entry.id for ns in result):
            ctx.error(
                f"{location} ({entry.id})",
                f"duplicate id {entry.id!r}; it is ignored",
            )
            continue
        result.append(NamespaceConfig(id=entry.id, title=entry.title))
    return tuple(result)
