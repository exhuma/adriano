"""
Identity of ADRs across namespaces.

An ADR is identified by its namespace and its authored UUID
(:class:`AdrId`). The same UUID in two namespaces is two ADRs; nothing
compares UUIDs across namespaces. A namespace id appears in URLs and in
qualified links (``<namespace>:<uuid>``), so it is restricted to
lower-case letters, digits and hyphens (no ``:``).

Public API: :data:`NAMESPACE_PATTERN`, :func:`is_namespace_id`,
:class:`AdrId`.
"""

import re
import uuid
from dataclasses import dataclass

#: Allowed namespace ids: at most 63 characters, starting alphanumeric.
NAMESPACE_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"

_NAMESPACE_RE = re.compile(NAMESPACE_PATTERN)


def is_namespace_id(text: str) -> bool:
    """
    Tell whether ``text`` as a whole is a valid namespace id.

    This is the one rule for the namespace part of a qualified id: the
    whole text must match, so a trailing newline is rejected.

    :param text: The candidate namespace id.
    :returns: ``True`` for a valid namespace id.
    """
    return _NAMESPACE_RE.fullmatch(text) is not None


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
    def parse(cls, text: str) -> AdrId:
        """
        Parse the qualified form ``<namespace>:<uuid>``.

        :param text: The text to parse (the output of :meth:`__str__`).
        :returns: The identity.
        :raises ValueError: If the namespace or the UUID is malformed,
            or the text is not qualified.
        """
        prefix, separator, rest = text.partition(":")
        if not separator or not is_namespace_id(prefix):
            raise ValueError(f"invalid namespace in {text!r}")
        return cls(prefix, uuid.UUID(rest))
