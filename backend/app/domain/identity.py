"""
Identity of ADRs across spaces.

An ADR is identified by its space and its authored UUID
(:class:`AdrId`). The same UUID in two spaces is two ADRs; nothing
compares UUIDs across spaces. A space id appears in URLs and in
qualified links (``<space>:<uuid>``), so it is restricted to
lower-case letters, digits and hyphens (no ``:``).
"""

import re
import uuid
from dataclasses import dataclass

#: Allowed space ids: at most 63 characters, starting alphanumeric.
SPACE_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"

_SPACE_RE = re.compile(SPACE_PATTERN)


def is_space_id(text: str) -> bool:
    """
    Tell whether ``text`` as a whole is a valid space id.

    This is the one rule for the space part of a qualified id: the
    whole text must match, so a trailing newline is rejected.

    :param text: The candidate space id.
    :returns: ``True`` for a valid space id.
    """
    return _SPACE_RE.fullmatch(text) is not None


@dataclass(frozen=True, slots=True, order=True)
class AdrId:
    """
    The identity of one ADR: its space and its authored UUID.

    :param space: Space id.
    :param uuid: Authored UUID, unique within the space.
    """

    space: str
    uuid: uuid.UUID

    def __str__(self) -> str:
        """
        Render the qualified form stored in ``record.links``.

        :returns: ``<space>:<uuid>``.
        """
        return f"{self.space}:{self.uuid}"

    @classmethod
    def parse(cls, text: str) -> AdrId:
        """
        Parse the qualified form ``<space>:<uuid>``.

        :param text: The text to parse (the output of :meth:`__str__`).
        :returns: The identity.
        :raises ValueError: If the space or the UUID is malformed,
            or the text is not qualified.
        """
        prefix, separator, rest = text.partition(":")
        if not separator or not is_space_id(prefix):
            raise ValueError(f"invalid space in {text!r}")
        return cls(prefix, uuid.UUID(rest))
