"""
SQL conditions that apply a caller's visibility.

Every read of the PostgreSQL store adds one of these to its ``WHERE``
clause (see :mod:`app.storage.port`), never filters in Python after
loading:

- :func:`rows_visible` for record rows: a row is visible when its
  namespace is in :attr:`~app.domain.visibility.Visibility.full`, or
  when it is a published row of a namespace in
  :attr:`~app.domain.visibility.Visibility.published`.
- :func:`decisions_visible` for decisions: those of the namespaces in
  ``full``, and those of the published ADRs of the namespaces in
  ``published``. Only ``full`` shows who decided and why; the reads
  redact the rest in SQL with a ``CASE`` on :func:`fully_visible`
  (:mod:`app.storage.postgres.events`).
- :func:`fully_visible` for Not indexed entries and registrations,
  which only ``full`` reveals.

An empty set compiles to a condition that is always false, so an empty
visibility matches nothing.

Where a read returns rows the caller may see only in part, the hidden
linkers (:mod:`app.storage.postgres.record_listings`) and the decisions
at the published level (:mod:`app.storage.postgres.events`), it selects
the columns that must stay hidden with :func:`shown_if`: a ``CASE``
replaces their values with ``NULL`` where the caller may not see them,
so the values never leave the database.

Public API: :func:`rows_visible`, :func:`decisions_visible`,
:func:`fully_visible`, :func:`shown_if`.
"""

from typing import Any

from sqlalchemy import (
    Column,
    ColumnElement,
    FromClause,
    Label,
    Table,
    and_,
    case,
    exists,
    false,
    null,
    or_,
)

from app.domain.visibility import Visibility
from app.storage.postgres.models import RecordRow
from app.storage.values import RecordState

_RECORD: Table = RecordRow.__table__  # type: ignore[assignment]


def fully_visible(
    namespace: ColumnElement[str], visibility: Visibility
) -> ColumnElement[bool]:
    """
    Match rows of the namespaces the caller sees fully.

    :param namespace: The ``namespace`` column of the filtered table.
    :param visibility: What the caller may see.
    :returns: The condition; always false without ``full`` namespaces.
    """
    if not visibility.full:
        return false()
    return namespace.in_(sorted(visibility.full))


def rows_visible(
    table: FromClause, visibility: Visibility
) -> ColumnElement[bool]:
    """
    Match the record rows the caller may see.

    :param table: ``record`` or an alias of it (``namespace`` and
        ``kind`` columns).
    :param visibility: What the caller may see.
    :returns: The condition; always false for an empty visibility.
    """
    conditions = [fully_visible(table.c.namespace, visibility)]
    if visibility.published:
        conditions.append(
            and_(
                table.c.namespace.in_(sorted(visibility.published)),
                table.c.kind == RecordState.PUBLISHED.value,
            )
        )
    return or_(*conditions)


def decisions_visible(
    table: FromClause, visibility: Visibility
) -> ColumnElement[bool]:
    """
    Match the decision events the caller may see.

    At the published level only the decisions of ADRs with a published
    row are visible: an ADR that is only proposed stays hidden, its
    decisions with it.

    :param table: ``decision_event`` (``namespace`` and ``adr_uuid``
        columns).
    :param visibility: What the caller may see.
    :returns: The condition; always false for an empty visibility.
    """
    conditions = [fully_visible(table.c.namespace, visibility)]
    if visibility.published:
        published_adr = exists().where(
            _RECORD.c.namespace == table.c.namespace,
            _RECORD.c.adr_uuid == table.c.adr_uuid,
            _RECORD.c.kind == RecordState.PUBLISHED.value,
        )
        conditions.append(
            and_(
                table.c.namespace.in_(sorted(visibility.published)),
                published_adr,
            )
        )
    return or_(*conditions)


def shown_if(condition: ColumnElement[bool], column: Column[Any]) -> Label[Any]:
    """
    Select a column only where a condition holds.

    :param condition: When the value may be shown, e.g.
        :func:`fully_visible` or :func:`rows_visible`.
    :param column: The column.
    :returns: The column under its own name; SQL ``NULL`` where
        *condition* is false.
    """
    return case((condition, column), else_=null()).label(column.name)
