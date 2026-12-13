"""
SQL conditions that apply a caller's visibility.

Every read of the PostgreSQL store adds one of these to its ``WHERE``
clause (see :mod:`app.storage.port`), never filters in Python after
loading:

- :func:`rows_visible` for record rows: a row is visible when its
  namespace is in :attr:`~app.domain.visibility.Visibility.full`, or
  when it is a published row of a namespace in
  :attr:`~app.domain.visibility.Visibility.published`.
- :func:`fully_visible` for decisions, Not indexed entries and
  registrations, which only ``full`` reveals.

An empty set compiles to a condition that is always false, so an empty
visibility matches nothing.

Public API: :func:`rows_visible`, :func:`fully_visible`.
"""

from sqlalchemy import ColumnElement, FromClause, and_, false, or_

from app.domain.visibility import Visibility
from app.storage.values import RecordState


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
