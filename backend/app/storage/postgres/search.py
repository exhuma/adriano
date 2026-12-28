"""
Full-text search over the record rows.

Each hit carries its approval state from
:func:`app.storage.postgres.approval_sql.approval_join`, the SQL mirror
of :func:`app.domain.approval.evaluate`, under the policy of the hit's
space.

Without the "needs approval" filter the state does not restrict the
rows, so the page is selected first and only its rows are joined to
the decision events; with the filter the join precedes ``LIMIT``.

The ``record_kind`` filter (decisions / errata) and the ``draft``
filter are plain WHERE conditions shared by both paths, so they combine
with every other filter including "needs approval".

**Order.** :class:`~app.storage.port.SearchSort` picks a descending
leading key (text rank for ``relevance`` with a query, ``updated_at``
for ``recent``, none for ``title``) followed by the lower-cased title
and the row key (space, UUID, state, ref), so equal leading keys
still give stable pages. Both page
paths (with and without "needs approval") use the same key list.

Text queries use ``websearch_to_tsquery`` with the ``simple``
configuration (exact tokens: identifiers, UUIDs, paths) OR'ed with the
``english`` configuration (stemmed body words), matching how the
``record.search`` vector is built by the migration trigger.

**One hit per ADR.** :func:`_target_rows` keeps, per ADR (space
and UUID), only the row the catalog shows for it: the published row,
else the most recently updated candidate (ties broken by ref, the rule
of :func:`app.services.record_lookup.find_record`). With the ``state``
filter set, the filter picks the row kind instead: ``published`` is
already one row per ADR, ``candidate`` keeps the newest candidate of
each ADR. The text query and the other filters apply to that row.
The ``spaces`` filter restricts the rows to the given spaces.

**Visibility.** Only rows the caller may see take part
(:func:`~app.storage.postgres.visibility_sql.rows_visible`, a WHERE
condition shared by both paths): a space filter naming a hidden
space matches nothing, and where only published rows are visible
an ADR without a published row has no hit.
"""

from collections.abc import Mapping

from sqlalchemy import (
    ColumnElement,
    FromClause,
    Label,
    Select,
    and_,
    exists,
    func,
    literal,
    literal_column,
    or_,
    select,
)
from sqlalchemy.orm import Session

from app.domain.approval import Policy
from app.domain.visibility import Visibility
from app.storage.port import (
    MAX_PAGE_SIZE,
    RecordState,
    SearchFilters,
    SearchPage,
    SearchQuery,
    SearchSort,
)
from app.storage.postgres import convert
from app.storage.postgres.approval_sql import (
    NEEDS_APPROVAL_STATES,
    approval_join,
)
from app.storage.postgres.records import RECORD
from app.storage.postgres.sources import source_name
from app.storage.postgres.visibility_sql import rows_visible

_SIMPLE = literal_column("'simple'::regconfig")
_ENGLISH = literal_column("'english'::regconfig")

_SEARCH_COLUMNS = (
    "space",
    "kind",
    "source_id",
    "project",
    "path",
    "ref",
    "adr_uuid",
    "digest",
    "title",
    "record_kind",
    "draft",
    "decision_date",
    "decision_date_inferred",
    "issues",
    "links",
)

#: Labels of the sort keys carried by the paged subquery.
_RANK = "search_rank"
_UPDATED_KEY = "updated_key"
_TITLE_KEY = "title_key"


#: Row key columns closing every sort order (a row is unique by them).
_ROW_KEY = ("space", "adr_uuid", "kind", "ref")


def _same_adr(left: FromClause, right: FromClause) -> ColumnElement[bool]:
    """
    Match the ADR (space and UUID) of two relations.

    :param left: Relation with ``space`` and ``adr_uuid``.
    :param right: Relation with ``space`` and ``adr_uuid``.
    :returns: The equality.
    """
    return and_(
        left.c.space == right.c.space,
        left.c.adr_uuid == right.c.adr_uuid,
    )


def _tsquery(query: str | None) -> ColumnElement | None:
    """
    Build the combined ``simple`` OR ``english`` text query.

    :param query: User text.
    :returns: A ``tsquery`` expression, or ``None`` for a blank query.
    """
    text = (query or "").strip()
    if not text:
        return None
    simple = func.websearch_to_tsquery(_SIMPLE, text)
    english = func.websearch_to_tsquery(_ENGLISH, text)
    return simple.op("||")(english)


def _target_rows(kind: RecordState | None) -> ColumnElement[bool]:
    """
    Restrict the rows to one per ADR (see the module docstring).

    :param kind: The ``state`` filter, if any.
    :returns: The condition on ``record``.
    """
    other = RECORD.alias("other")
    candidate = literal(RecordState.CANDIDATE.value)
    published = literal(RecordState.PUBLISHED.value)
    newer = (
        _same_adr(other, RECORD),
        other.c.kind == candidate,
        or_(
            other.c.updated_at > RECORD.c.updated_at,
            and_(
                other.c.updated_at == RECORD.c.updated_at,
                other.c.ref > RECORD.c.ref,
            ),
        ),
    )
    newest_candidate = and_(RECORD.c.kind == candidate, ~exists().where(*newer))
    if kind is RecordState.PUBLISHED:
        return RECORD.c.kind == published
    if kind is RecordState.CANDIDATE:
        return newest_candidate
    held = exists().where(_same_adr(other, RECORD), other.c.kind == published)
    return or_(RECORD.c.kind == published, and_(~held, newest_candidate))


def _conditions(
    filters: SearchFilters,
    tsquery: ColumnElement | None,
    visibility: Visibility,
) -> list[ColumnElement[bool]]:
    """
    Translate the state-independent filters into WHERE conditions.

    :param filters: Search filters (``needs_approval`` is handled by
        the caller).
    :param tsquery: Text query, if any.
    :param visibility: What the caller may see.
    :returns: Conditions to AND together.
    """
    result: list[ColumnElement[bool]] = [
        rows_visible(RECORD, visibility),
        _target_rows(filters.kind),
    ]
    if filters.spaces is not None:
        result.append(RECORD.c.space.in_(sorted(filters.spaces)))
    if filters.source_id is not None:
        result.append(RECORD.c.source_id == filters.source_id)
    if filters.project is not None:
        result.append(RECORD.c.project == filters.project)
    if filters.record_kind is not None:
        result.append(RECORD.c.record_kind == filters.record_kind.value)
    if filters.draft is not None:
        result.append(RECORD.c.draft == filters.draft)
    if tsquery is not None:
        result.append(RECORD.c.search.op("@@")(tsquery))
    return result


def _check_bounds(page: int, page_size: int) -> None:
    """
    Validate pagination arguments.

    :param page: 1-based page number.
    :param page_size: Page size.
    :raises ValueError: If out of bounds.
    """
    if page < 1:
        raise ValueError(f"page must be >= 1, got {page}")
    if not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError(
            f"page_size must be between 1 and {MAX_PAGE_SIZE}, got {page_size}"
        )


def _lead_key(tsquery: ColumnElement | None, sort: SearchSort) -> Label | None:
    """
    Build the descending leading sort key of *sort*.

    :param tsquery: Text query, if any.
    :param sort: Requested order.
    :returns: The labelled key (``updated_at`` for ``recent``, the text
        rank for ``relevance`` with a query), or ``None`` when the order
        is title and row key only (``title``, or ``relevance`` without
        a query).
    """
    if sort is SearchSort.RECENT:
        return RECORD.c.updated_at.label(_UPDATED_KEY)
    if sort is SearchSort.RELEVANCE and tsquery is not None:
        return func.ts_rank(RECORD.c.search, tsquery).label(_RANK)
    return None


def _sort_keys(lead: Label | None) -> list[ColumnElement]:
    """
    Build the result order over ``record``: lead key, title, row key.

    :param lead: Leading key from :func:`_lead_key`, if any.
    :returns: Sort expressions, in order (the row key columns last).
    """
    keys: list[ColumnElement] = [] if lead is None else [lead]
    keys.append(func.lower(RECORD.c.title).label(_TITLE_KEY))
    keys += [RECORD.c[name] for name in _ROW_KEY]
    return keys


def _key_columns(
    relation: FromClause, lead: Label | None
) -> list[ColumnElement]:
    """
    Select the sort keys of :func:`_sort_keys` from a subquery.

    :param relation: Subquery exposing the labelled sort keys.
    :param lead: Leading key from :func:`_lead_key`, if any.
    :returns: The key columns, in order.
    """
    names = ([] if lead is None else [lead.name]) + [_TITLE_KEY, *_ROW_KEY]
    return [relation.c[name] for name in names]


def _order(
    keys: list[ColumnElement], lead: Label | None
) -> list[ColumnElement]:
    """
    Turn sort keys into ORDER BY expressions (lead key descending).

    :param keys: Keys from :func:`_sort_keys` or :func:`_key_columns`.
    :param lead: Leading key from :func:`_lead_key`, if any.
    :returns: ORDER BY expressions.
    """
    if lead is None:
        return keys
    return [keys[0].desc(), *keys[1:]]


def _needs_approval_page(
    conditions: list[ColumnElement[bool]],
    lead: Label | None,
    policies: Mapping[str, Policy],
    visibility: Visibility,
) -> tuple[Select, Select]:
    """
    Build count and page queries filtered to records needing approval.

    The state join precedes ``LIMIT`` because it restricts the rows.

    :param conditions: State-independent WHERE conditions.
    :param lead: Leading sort key from :func:`_lead_key`, if any.
    :param policies: Policy per space (see
        :func:`~app.storage.postgres.approval_sql.approval_join`).
    :param visibility: What the caller may see.
    :returns: ``(count query, unpaginated ordered page query)``.
    """
    source, state = approval_join(RECORD, policies, visibility)
    needed = state.in_([code.value for code in NEEDS_APPROVAL_STATES])
    where = [*conditions, needed]
    count = select(func.count()).select_from(source).where(*where)
    columns = [RECORD.c[name] for name in _SEARCH_COLUMNS]
    keys = _sort_keys(lead)
    inner = (
        select(*columns, *keys[: -len(_ROW_KEY)], state.label("approval_state"))
        .select_from(source)
        .where(*where)
        .subquery("hit")
    )
    page = select(
        *(inner.c[name] for name in _SEARCH_COLUMNS),
        source_name(inner.c.source_id),
        inner.c.approval_state,
    ).order_by(*_order(_key_columns(inner, lead), lead))
    return count, page


def _browse_page(
    conditions: list[ColumnElement[bool]],
    lead: Label | None,
    policies: Mapping[str, Policy],
    visibility: Visibility,
    limit: int,
    offset: int,
) -> tuple[Select, Select]:
    """
    Build count and page queries without the state filter.

    The page is selected first; only its rows are joined to the
    decision events for their state.

    :param conditions: State-independent WHERE conditions.
    :param lead: Leading sort key from :func:`_lead_key`, if any.
    :param policies: Policy per space (see
        :func:`~app.storage.postgres.approval_sql.approval_join`).
    :param visibility: What the caller may see.
    :param limit: Page size.
    :param offset: Rows to skip.
    :returns: ``(count query, paginated ordered page query)``.
    """
    count = select(func.count()).select_from(RECORD).where(*conditions)
    keys = _sort_keys(lead)
    columns = [
        RECORD.c[name] for name in _SEARCH_COLUMNS if name not in _ROW_KEY
    ]
    paged = (
        select(*columns, *keys)
        .where(*conditions)
        .order_by(*_order(keys, lead))
        .limit(limit)
        .offset(offset)
        .subquery("paged")
    )
    source, state = approval_join(paged, policies, visibility)
    page = (
        select(
            *(paged.c[name] for name in _SEARCH_COLUMNS),
            source_name(paged.c.source_id),
            state.label("approval_state"),
        )
        .select_from(source)
        .order_by(*_order(_key_columns(paged, lead), lead))
    )
    return count, page


def search(
    session: Session,
    query: SearchQuery,
    policies: Mapping[str, Policy],
    visibility: Visibility,
) -> SearchPage:
    """
    Run a filtered, paginated full-text search over the visible rows.

    :param session: Unit-of-work session.
    :param query: Text, filters, order (see
        :class:`~app.storage.port.SearchSort`) and page.
    :param policies: Policy per visible space.
    :param visibility: What the caller may see.
    :returns: The page.
    :raises ValueError: If the page or page size is out of bounds.
    """
    page, page_size = query.page, query.page_size
    _check_bounds(page, page_size)
    tsquery = _tsquery(query.text)
    conditions = _conditions(query.filters, tsquery, visibility)
    lead = _lead_key(tsquery, query.sort)
    offset = (page - 1) * page_size
    if query.filters.needs_approval:
        count, stmt = _needs_approval_page(
            conditions, lead, policies, visibility
        )
        stmt = stmt.limit(page_size).offset(offset)
    else:
        count, stmt = _browse_page(
            conditions, lead, policies, visibility, page_size, offset
        )
    total = session.execute(count).scalar_one()
    rows = session.execute(stmt).mappings()
    return SearchPage(
        items=tuple(convert.search_item(row) for row in rows),
        total=total,
        page=page,
        page_size=page_size,
    )
