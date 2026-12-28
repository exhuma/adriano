"""
Read-only views of the sources and of the search facets.

Same rules as :mod:`app.services.search` (a
:class:`~app.storage.port.CatalogStore` inside the caller's unit of
work, plain dataclasses out, no FastAPI).

Every reader of a space sees whether its sources are up to date. The
problems of a source are only filled in for its managers, ``None``
otherwise: they can name hosts, paths and accounts.

The facets list the visible spaces and, per space, its sources and their
projects, so the search UI can offer a space filter next to the source
and project filters.
"""

import datetime
import uuid
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from app.domain.visibility import Visibility
from app.storage.port import (
    CatalogStore,
    SourceState,
    SyncActivity,
    SyncStatus,
)

__all__ = [
    "CatalogFacets",
    "FacetProject",
    "FacetSource",
    "FacetSpace",
    "SourceSummary",
    "get_facets",
    "is_stale",
    "is_waiting",
    "list_sources",
]

#: A runner takes a job within seconds, or a few minutes when it is busy.
_PATIENCE = datetime.timedelta(minutes=5)


def is_waiting(since: datetime.datetime | None, now: datetime.datetime) -> bool:
    """
    Tell whether a sync has been waiting for a runner for too long.

    :param since: When the sync was asked for; ``None`` if none waits.
    :param now: The current time.
    :returns: ``True`` if probably no runner can do it.
    """
    return since is not None and now - since > _PATIENCE


def is_stale(source: SourceState | None, now: datetime.datetime) -> bool:
    """
    Tell whether the indexed content of a source may be out of date.

    :param source: The source, or ``None`` if unknown.
    :param now: The current time.
    :returns: ``True`` if it was never read, the latest sync failed, or
        the latest success is older than two intervals.
    """
    if source is None or source.last_success_at is None:
        return True
    if source.last_status is SyncStatus.FAILED:
        return True
    return now - source.last_success_at > 2 * source.interval + _PATIENCE


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceSummary:
    """
    How one source is doing.

    :param id: Id of the source.
    :param space: Short name of its space.
    :param name: Name the managers gave it.
    :param adapter: Kind of source: ``git``, ``gitlab`` or ``folder``.
    :param activity: What happens right now.
    :param waiting_for_runner: Whether its sync has been waiting for a
        runner for minutes.
    :param last_attempt_at: End of the latest sync.
    :param last_success_at: End of the latest sync that did not fail.
    :param last_status: How the latest sync ended.
    :param problems: What the latest sync reported; ``None`` unless the
        caller manages the space.
    :param stale: Whether the indexed content may be out of date.
    :param not_indexed_count: Documents of this source that are not
        indexed (see :mod:`app.services.not_indexed_view`).
    """

    id: uuid.UUID
    space: str
    name: str
    adapter: str
    activity: SyncActivity
    waiting_for_runner: bool
    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: SyncStatus
    problems: tuple[Mapping[str, str], ...] | None
    stale: bool
    not_indexed_count: int


def list_sources(
    store: CatalogStore,
    now: datetime.datetime,
    *,
    visibility: Visibility,
    managed: Collection[str],
) -> tuple[SourceSummary, ...]:
    """
    List the visible sources and how they are doing.

    :param store: Store of the caller's unit of work.
    :param now: The current time.
    :param visibility: What the caller may see.
    :param managed: Spaces the caller manages.
    :returns: The sources by space, each space in its own order.
    """
    not_indexed = store.count_not_indexed(visibility=visibility)
    return tuple(
        SourceSummary(
            id=source.id,
            space=source.space,
            name=source.name,
            adapter=source.adapter,
            activity=source.activity,
            waiting_for_runner=is_waiting(source.waiting_since, now),
            last_attempt_at=source.last_attempt_at,
            last_success_at=source.last_success_at,
            last_status=source.last_status,
            problems=source.problems if source.space in managed else None,
            stale=is_stale(source, now),
            not_indexed_count=not_indexed.get(source.id, 0),
        )
        for source in store.list_sources(visibility=visibility)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FacetProject:
    """
    Record count of one project within a source.

    :param project: Project path.
    :param count: Number of decision rows (published and candidate)
        in it; errata are not counted.
    """

    project: str
    count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class FacetSource:
    """
    One source's projects, for the filter select.

    :param space: Space of the source.
    :param source_id: Id of the source.
    :param source: Name of the source.
    :param count: Total rows across the source's projects.
    :param projects: Projects of this source, with their counts.
    """

    space: str
    source_id: uuid.UUID
    source: str
    count: int
    projects: tuple[FacetProject, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FacetSpace:
    """
    One space, for the space filter select.

    :param slug: Short name.
    :param name: Display name.
    :param count: Total rows across the space's sources.
    """

    slug: str
    name: str
    count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogFacets:
    """
    Filter options for the search UI.

    :param spaces: Spaces with their counts.
    :param sources: Sources with their space, projects and counts.
    """

    spaces: tuple[FacetSpace, ...]
    sources: tuple[FacetSource, ...]


def get_facets(
    store: CatalogStore,
    names: Mapping[str, str],
    *,
    visibility: Visibility,
) -> CatalogFacets:
    """
    Build the space/source/project filter options with counts.

    :param store: Store of the caller's unit of work.
    :param names: Display names of the visible spaces by short name.
    :param visibility: What the caller may see; hidden spaces get
        no facet.
    :returns: The facets, spaces and sources ordered as
        :meth:`~app.storage.port.CatalogStore.list_facets` returns them.
    """
    by_source: dict[tuple[str, uuid.UUID, str], list[FacetProject]] = (
        defaultdict(list)
    )
    for entry in store.list_facets(visibility=visibility):
        by_source[entry.space, entry.source_id, entry.source].append(
            FacetProject(project=entry.project, count=entry.count)
        )
    sources = tuple(
        FacetSource(
            space=space,
            source_id=source_id,
            source=source,
            count=sum(project.count for project in projects),
            projects=tuple(projects),
        )
        for (space, source_id, source), projects in by_source.items()
    )
    counts: dict[str, int] = defaultdict(int)
    for found in sources:
        counts[found.space] += found.count
    return CatalogFacets(
        spaces=tuple(
            FacetSpace(slug=slug, name=names.get(slug, slug), count=count)
            for slug, count in counts.items()
        ),
        sources=sources,
    )
