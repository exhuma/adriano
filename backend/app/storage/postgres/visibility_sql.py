"""
SQL conditions that apply a caller's visibility.

Every read of the PostgreSQL store adds one of these to its ``WHERE``
clause (see :mod:`app.storage.port`), never filters in Python after
loading:

- :func:`rows_visible` for record rows: a row is visible when its
  space is in :attr:`~app.domain.visibility.Visibility.full`, or
  when it is a published row of a space in
  :attr:`~app.domain.visibility.Visibility.published`.
- :func:`decisions_visible` for decisions: those of the spaces in
  ``full``, and those about published text of the published ADRs of the
  spaces in ``published``. Only ``full`` shows who decided and why; the reads
  redact the rest in SQL with a ``CASE`` on :func:`fully_visible`
  (:mod:`app.storage.postgres.events`).
- :func:`fully_visible` for Not indexed entries and sources,
  which only ``full`` reveals.

An empty set compiles to a condition that is always false, so an empty
visibility matches nothing.

Where a read returns rows the caller may see only in part, the hidden
linkers (:mod:`app.storage.postgres.record_listings`) and the decisions
at the published level (:mod:`app.storage.postgres.events`), it selects
the columns that must stay hidden with :func:`shown_if`: a ``CASE``
replaces their values with ``NULL`` where the caller may not see them,
so the values never leave the database.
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
    space: ColumnElement[str], visibility: Visibility
) -> ColumnElement[bool]:
    """
    Match rows of the spaces the caller sees fully.

    :param space: The ``space`` column of the filtered table.
    :param visibility: What the caller may see.
    :returns: The condition; always false without ``full`` spaces.
    """
    if not visibility.full:
        return false()
    return space.in_(sorted(visibility.full))


def rows_visible(
    table: FromClause, visibility: Visibility
) -> ColumnElement[bool]:
    """
    Match the record rows the caller may see.

    :param table: ``record`` or an alias of it (``space`` and
        ``kind`` columns).
    :param visibility: What the caller may see.
    :returns: The condition; always false for an empty visibility.
    """
    conditions = [fully_visible(table.c.space, visibility)]
    if visibility.published:
        conditions.append(
            and_(
                table.c.space.in_(sorted(visibility.published)),
                table.c.kind == RecordState.PUBLISHED.value,
            )
        )
    return or_(*conditions)


def decisions_visible(
    table: FromClause, visibility: Visibility
) -> ColumnElement[bool]:
    """
    Match the decision events the caller may see.

    At the published level only decisions about published text are
    visible: those on the text that is published now, and those recorded
    on a published row that has changed since. An ADR that is only
    proposed stays hidden, and so does a decision on a proposed change:
    it would tell that the proposal exists.

    :param table: ``decision_event`` or an alias of it.
    :param visibility: What the caller may see.
    :returns: The condition; always false for an empty visibility.
    """
    conditions = [fully_visible(table.c.space, visibility)]
    if visibility.published:
        published = RecordState.PUBLISHED.value
        published_adr = exists().where(
            _RECORD.c.space == table.c.space,
            _RECORD.c.adr_uuid == table.c.adr_uuid,
            _RECORD.c.kind == published,
            or_(
                _RECORD.c.digest == table.c.digest,
                table.c.provenance["kind"].astext == published,
            ),
        )
        conditions.append(
            and_(
                table.c.space.in_(sorted(visibility.published)),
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
