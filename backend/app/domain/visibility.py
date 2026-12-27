"""
What a caller may see of the catalog.

A :class:`Visibility` names the spaces whose rows a caller may
read. Every read method of the storage port takes one and filters by
it in SQL (:mod:`app.storage.port`), so a hidden row never leaves the
database:

- ``full``: every row of the space -- published rows, candidates,
  decisions, Not indexed entries and registrations. A ``read`` grant
  gives this level.
- ``published``: only the published record rows of the space,
  and the decisions on them without who decided and why (redacted in
  SQL); candidates, Not indexed entries and registrations stay hidden.
  A public space shows this level to callers who cannot read it
  (ADR 0028).

A space in neither set is invisible, and an empty visibility sees
nothing. System callers (ingest, polls, push intake, seeding, the CLI)
see the spaces they work in fully, through :meth:`Visibility.internal`.
"""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Visibility:
    """
    The spaces a caller may read, and how much of each.

    :param full: Spaces whose rows are all visible.
    :param published: Spaces of which only the published record
        rows, and the redacted decisions on them, are visible.
    """

    full: frozenset[str] = frozenset()
    published: frozenset[str] = frozenset()

    @property
    def spaces(self) -> frozenset[str]:
        """
        List every space of which some rows are visible.

        :returns: ``full`` and ``published`` together.
        """
        return self.full | self.published

    def can_read(self, space: str) -> bool:
        """
        Tell whether some rows of a space are visible.

        :param space: Space id.
        :returns: ``True`` if the space is visible at either level.
        """
        return space in self.full or space in self.published

    def reads_fully(self, space: str) -> bool:
        """
        Tell whether every row of a space is visible.

        :param space: Space id.
        :returns: ``True`` if the space is visible at the full
            level, ``False`` at the published level or not at all.
        """
        return space in self.full

    @classmethod
    def internal(cls, spaces: Iterable[str]) -> Visibility:
        """
        Full visibility for system callers (ingest, poll, CLI).

        :param spaces: The spaces the caller works in.
        :returns: A visibility that sees every row of them.
        """
        return cls(full=frozenset(spaces))
