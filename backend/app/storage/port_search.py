"""
Catalog search and its facets.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`SearchStore` only to compose
the store; services depend on :mod:`app.storage.port`.

Both reads take the caller's :class:`~app.domain.visibility.Visibility`
(see :mod:`app.storage.port`).

Public API: :class:`SearchStore`.
"""

from collections.abc import Mapping
from typing import Protocol

from app.domain.approval import Policy
from app.domain.visibility import Visibility
from app.storage.search_values import FacetEntry, SearchPage, SearchQuery


class SearchStore(Protocol):
    """Catalog search and its facets."""

    def list_facets(self, *, visibility: Visibility) -> list[FacetEntry]:
        """
        Count decision ADRs per namespace, source and project.

        Counts distinct ADRs (an ADR with candidates counts once), from
        the visible published and candidate rows, but not errata
        (matching the default ``record_type=decision`` search).

        :param visibility: What the caller may see.
        :returns: One entry per non-empty ``(namespace, source_id,
            project)``, ordered by namespace, source id and project.
        """
        ...

    def search(
        self,
        query: SearchQuery,
        *,
        policies: Mapping[str, Policy | None],
        visibility: Visibility,
    ) -> SearchPage:
        """
        Full-text search with filters and bounded pagination.

        Hits are ordered by the query's sort (see
        :class:`~app.storage.port.SearchSort`); ``relevance`` ranks by
        relevance when there is a text, else orders by title. Only
        visible rows are hits; a namespace filter naming a hidden
        namespace matches nothing.

        :param query: Text, filters, order and page.
        :param policies: The approval policy of each namespace
            (``None`` when missing or invalid), used for approval
            states; hits of a namespace not in the mapping are
            ``policy_missing``.
        :param visibility: What the caller may see.
        :returns: The page.
        :raises ValueError: If the page or page size is out of bounds.
        """
        ...
