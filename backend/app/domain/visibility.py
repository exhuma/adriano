"""
What a caller may see of the catalog.

A :class:`Visibility` names the namespaces whose rows a caller may
read. Every read method of the storage port takes one and filters by
it in SQL (:mod:`app.storage.port`), so a hidden row never leaves the
database:

- ``full``: every row of the namespace -- published rows, candidates,
  decisions, Not indexed entries and registrations. A ``read`` grant
  gives this level.
- ``published``: only the published record rows of the namespace,
  and the decisions on them without who decided and why (redacted in
  SQL); candidates, Not indexed entries and registrations stay hidden.
  A public namespace shows this level to callers who cannot read it
  (ADR 0028).

A namespace in neither set is invisible, and an empty visibility sees
nothing. System callers (ingest, polls, push intake, seeding, the CLI)
see the namespaces they work in fully, through :meth:`Visibility.internal`.

Public API: :class:`Visibility`.
"""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Visibility:
    """
    The namespaces a caller may read, and how much of each.

    :param full: Namespaces whose rows are all visible.
    :param published: Namespaces of which only the published record
        rows, and the redacted decisions on them, are visible.
    """

    full: frozenset[str] = frozenset()
    published: frozenset[str] = frozenset()

    @property
    def namespaces(self) -> frozenset[str]:
        """
        List every namespace of which some rows are visible.

        :returns: ``full`` and ``published`` together.
        """
        return self.full | self.published

    def can_read(self, namespace: str) -> bool:
        """
        Tell whether some rows of a namespace are visible.

        :param namespace: Namespace id.
        :returns: ``True`` if the namespace is visible at either level.
        """
        return namespace in self.full or namespace in self.published

    def reads_fully(self, namespace: str) -> bool:
        """
        Tell whether every row of a namespace is visible.

        :param namespace: Namespace id.
        :returns: ``True`` if the namespace is visible at the full
            level, ``False`` at the published level or not at all.
        """
        return namespace in self.full

    @classmethod
    def internal(cls, namespaces: Iterable[str]) -> Visibility:
        """
        Full visibility for system callers (ingest, poll, CLI).

        :param namespaces: The namespaces the caller works in.
        :returns: A visibility that sees every row of them.
        """
        return cls(full=frozenset(namespaces))
