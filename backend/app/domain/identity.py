"""
Identity of ADRs across namespaces.

An ADR is identified by its namespace and its authored UUID
(:class:`AdrId`). The same UUID in two namespaces is two ADRs; nothing
compares UUIDs across namespaces. A namespace id appears in URLs and in
qualified links (``<namespace>:<uuid>``), so it is restricted to
lower-case letters, digits and hyphens (no ``:``).

Public API: :data:`NAMESPACE_PATTERN`, :class:`AdrId`.
"""

import re
import uuid
from dataclasses import dataclass

#: Allowed namespace ids: at most 63 characters, starting alphanumeric.
NAMESPACE_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"

_NAMESPACE_RE = re.compile(NAMESPACE_PATTERN)


@dataclass(frozen=True, slots=True, order=True)
class AdrId:
    """
    The identity of one ADR: its namespace and its authored UUID.

    :param namespace: Namespace id.
    :param uuid: Authored UUID, unique within the namespace.
    """

    namespace: str
    uuid: uuid.UUID

    def __str__(self) -> str:
        """
        Render the qualified form stored in ``record.links``.

        :returns: ``<namespace>:<uuid>``.
        """
        return f"{self.namespace}:{self.uuid}"

    @classmethod
    def parse(cls, text: str, *, namespace: str) -> AdrId:
        """
        Parse a bare UUID or a qualified ``<namespace>:<uuid>``.

        :param text: The text to parse.
        :param namespace: Namespace of a bare UUID (the linking ADR's).
        :returns: The identity.
        :raises ValueError: If the namespace or the UUID is malformed.
        """
        prefix, separator, rest = text.partition(":")
        if not separator:
            return cls(namespace, uuid.UUID(text))
        if _NAMESPACE_RE.match(prefix) is None:
            raise ValueError(f"invalid namespace in {text!r}")
        return cls(prefix, uuid.UUID(rest))
