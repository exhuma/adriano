"""
Read-only views of source registrations and search facets.

Same rules as :mod:`app.services.search` (a
:class:`~app.storage.port.CatalogStore` inside the caller's unit of
work, plain dataclasses out, no FastAPI, no source adapter).

The sources view lists the registrations a visibility shows, with
their Not indexed counts; a user's is
:attr:`~app.auth.access.CallerAccess.sources_visibility` (the
namespaces they can read or operate). Error details (``config_error``,
its code and ``last_error``) are only filled in for the namespaces the
caller operates, ``None`` otherwise: they can name hosts, paths and
accounts that only operators need.

The facets list the namespaces (with the configured title) and, per
namespace, its sources and their projects, so the search UI can offer
a namespace filter next to the source and project filters. They read
with the caller's visibility: hidden records and namespaces are left
out.

Public API: :class:`SourcesContext`, :class:`SourceSummary`,
:class:`FacetProject`, :class:`FacetSource`, :class:`FacetNamespace`,
:class:`CatalogFacets`, :func:`is_stale`, :func:`config_error_code`,
:func:`list_sources`, :func:`get_facets`.
"""

import datetime
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from app.catalog_config import CatalogConfig, SourceRegistration
from app.domain.frontmatter import JsonValue
from app.domain.visibility import Visibility
from app.sources.port import ConfigErrorCode
from app.storage.port import (
    CatalogStore,
    IntakeKind,
    PollStatus,
    Registration,
)

__all__ = [
    "CatalogFacets",
    "FacetNamespace",
    "FacetProject",
    "FacetSource",
    "SourceSummary",
    "SourcesContext",
    "config_error_code",
    "get_facets",
    "intake_kinds",
    "is_stale",
    "list_sources",
]


def intake_kinds(source: SourceRegistration | None) -> tuple[IntakeKind, ...]:
    """
    List a source's intake kinds in a stable order.

    :param source: The source configuration, or ``None`` if unknown.
    :returns: The kinds sorted by value; empty without a source.
    """
    if source is None:
        return ()
    return tuple(sorted(source.intake, key=lambda k: k.value))


def is_stale(
    registration: Registration | None,
    now: datetime.datetime,
    stale_after_minutes: int,
) -> bool:
    """
    Tell whether a registration's indexed content may be out of date.

    Stale when the registration never succeeded, its latest poll
    failed or was partial, or its latest success is older than
    *stale_after_minutes*.

    :param registration: The registration, or ``None`` if unknown.
    :param now: The current time (injected for testability).
    :param stale_after_minutes: Configured staleness threshold.
    :returns: Whether the registration is stale.
    """
    if registration is None or registration.last_success_at is None:
        return True
    if registration.last_status in (PollStatus.FAILED, PollStatus.PARTIAL):
        return True
    age = now - registration.last_success_at
    return age > datetime.timedelta(minutes=stale_after_minutes)


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceSummary:
    """
    One source registration's configuration and freshness.

    :param id: Registration id.
    :param namespace: Namespace the registration is stored in.
    :param type: Source type.
    :param enabled: Whether the registration may be polled / pushed to.
    :param config_error: Why the registration is disabled, if invalid.
    :param config_error_code: Stable code of *config_error*
        (see :func:`config_error_code`).
    :param intake: Enabled intake mechanisms, from the current
        configuration (empty for a registration removed from
        ``catalog.yaml``).
    :param published_ref: Configured published ref, from the current
        configuration (blank if removed from ``catalog.yaml``).
    :param last_attempt_at: Start of the latest poll attempt.
    :param last_success_at: Start of the latest fully successful poll.
    :param last_status: Outcome of the latest poll.
    :param last_error: Secret-free error details of the latest poll.
    :param stale: Whether the indexed content may be out of date.
    :param not_indexed_count: Documents of this registration that
        intake could not index (see :mod:`app.services.not_indexed_view`).
    """

    id: str
    namespace: str
    type: str
    enabled: bool
    config_error: str | None
    config_error_code: ConfigErrorCode | None
    intake: tuple[IntakeKind, ...]
    published_ref: str
    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: PollStatus
    last_error: JsonValue
    stale: bool
    not_indexed_count: int


def config_error_code(
    registration: Registration, config: SourceRegistration | None
) -> ConfigErrorCode | None:
    """
    Derive the stable code of a stored registration's config error.

    The stored ``config_error`` text is synced from the configuration
    loaded at startup (the same one passed here), so the code comes
    from that configuration; a stored registration missing from it was
    removed from ``catalog.yaml``.

    :param registration: The stored registration.
    :param config: Its current configuration, or ``None`` if removed.
    :returns: The code, or ``None`` without a config error.
    """
    if registration.config_error is None:
        return None
    if config is None:
        return ConfigErrorCode.REMOVED_FROM_CONFIG
    return config.config_error_code or ConfigErrorCode.OTHER


def _summary(
    registration: Registration,
    config: SourceRegistration | None,
    *,
    operated: bool,
    stale: bool,
    not_indexed_count: int,
) -> SourceSummary:
    """
    Describe one registration.

    :param registration: The stored registration.
    :param config: Its current configuration, or ``None`` if removed.
    :param operated: Whether the caller operates its namespace, which
        reveals the error details.
    :param stale: Whether the indexed content may be out of date.
    :param not_indexed_count: Its documents in the Not indexed list.
    :returns: The summary.
    """
    return SourceSummary(
        id=registration.id,
        namespace=registration.namespace,
        type=registration.type,
        enabled=registration.enabled,
        config_error=registration.config_error if operated else None,
        config_error_code=(
            config_error_code(registration, config) if operated else None
        ),
        intake=intake_kinds(config),
        published_ref=config.published_ref if config else "",
        last_attempt_at=registration.last_attempt_at,
        last_success_at=registration.last_success_at,
        last_status=registration.last_status,
        last_error=registration.last_error if operated else None,
        stale=stale,
        not_indexed_count=not_indexed_count,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcesContext:
    """
    What the sources listing is evaluated against, besides the caller.

    :param config_sources: The current configuration's registrations.
    :param now: The current time (injected for testability).
    :param stale_after_minutes: Configured staleness threshold.
    """

    config_sources: Sequence[SourceRegistration]
    now: datetime.datetime
    stale_after_minutes: int


def list_sources(
    store: CatalogStore,
    context: SourcesContext,
    *,
    visibility: Visibility,
    operated: frozenset[str],
) -> tuple[SourceSummary, ...]:
    """
    List the visible registrations with configuration and freshness.

    Registrations removed from ``catalog.yaml`` are still listed (they
    are disabled, never deleted, per ``sync_registrations``); their
    ``intake``/``published_ref`` are empty/blank since the current
    configuration no longer describes them.

    :param store: Store of the caller's unit of work.
    :param context: Configuration and clock.
    :param visibility: Which registrations, and whose Not indexed
        counts, the caller sees; a user's is
        :attr:`~app.auth.access.CallerAccess.sources_visibility`.
    :param operated: Namespaces the caller operates; only their
        registrations show error details.
    :returns: One summary per visible stored registration, ordered by
        id.
    """
    config_by_id = {source.id: source for source in context.config_sources}
    not_indexed = store.count_not_indexed(visibility=visibility)
    return tuple(
        _summary(
            registration,
            config_by_id.get(registration.id),
            operated=registration.namespace in operated,
            stale=is_stale(
                registration, context.now, context.stale_after_minutes
            ),
            not_indexed_count=not_indexed.get(registration.id, 0),
        )
        for registration in store.list_registrations(visibility=visibility)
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

    :param namespace: Namespace of the registration.
    :param source_id: Registration id.
    :param count: Total rows across the source's projects.
    :param projects: Projects of this source, with their counts.
    """

    namespace: str
    source_id: str
    count: int
    projects: tuple[FacetProject, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FacetNamespace:
    """
    One namespace, for the namespace filter select.

    :param id: Namespace id.
    :param title: Configured title; the id for a namespace no longer
        in the configuration.
    :param count: Total rows across the namespace's sources.
    """

    id: str
    title: str
    count: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogFacets:
    """
    Filter options for the search UI.

    :param namespaces: Namespaces with their counts.
    :param sources: Sources with their namespace, projects and counts.
    """

    namespaces: tuple[FacetNamespace, ...]
    sources: tuple[FacetSource, ...]


def get_facets(
    store: CatalogStore,
    config: CatalogConfig | None,
    *,
    visibility: Visibility,
) -> CatalogFacets:
    """
    Build the namespace/source/project filter options with counts.

    :param store: Store of the caller's unit of work.
    :param config: Catalog configuration (namespace titles), if any.
    :param visibility: What the caller may see; hidden namespaces get
        no facet.
    :returns: The facets, namespaces and sources ordered as
        :meth:`~app.storage.port.CatalogStore.list_facets` returns them.
    """
    by_source: dict[tuple[str, str], list[FacetProject]] = defaultdict(list)
    for entry in store.list_facets(visibility=visibility):
        by_source[entry.namespace, entry.source_id].append(
            FacetProject(project=entry.project, count=entry.count)
        )
    sources = tuple(
        FacetSource(
            namespace=namespace,
            source_id=source_id,
            count=sum(project.count for project in projects),
            projects=tuple(projects),
        )
        for (namespace, source_id), projects in by_source.items()
    )
    counts: dict[str, int] = defaultdict(int)
    for source in sources:
        counts[source.namespace] += source.count
    title_of = config.namespace_title if config else str
    return CatalogFacets(
        namespaces=tuple(
            FacetNamespace(id=ns, title=title_of(ns), count=count)
            for ns, count in counts.items()
        ),
        sources=sources,
    )
