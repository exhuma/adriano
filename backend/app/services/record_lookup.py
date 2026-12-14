"""
Find the record row a reader or reviewer addresses.

A record is addressed by its ADR (namespace and UUID), optionally with
a ref: the ref picks a candidate, no ref picks the published row. An
ADR that is only proposed (candidates, no published row) is shown
through its most recently updated candidate. An unknown namespace, and
a row the caller may not see, find nothing, exactly like an unknown
UUID. :func:`require_record` turns "nothing" into the one 404 every
route that addresses a record answers.

Public API: :class:`RecordAddress`, :func:`find_record`,
:func:`require_record`.
"""

from dataclasses import dataclass

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.errors import UnknownOrHiddenError
from app.storage.port import CatalogStore, StoredRecord


@dataclass(frozen=True, slots=True)
class RecordAddress:
    """
    The address of one record row.

    :param adr: The ADR (namespace and UUID).
    :param ref: A candidate's ref; ``None`` for the published row.
    """

    adr: AdrId
    ref: str | None = None


def find_record(
    store: CatalogStore, address: RecordAddress, *, visibility: Visibility
) -> StoredRecord | None:
    """
    Find the row of an ADR to show or decide.

    :param store: Store of the caller's unit of work.
    :param address: The ADR and optional ref.
    :param visibility: What the caller may see.
    :returns: With a ref: the candidate at *ref*, else the published row
        if it was read from *ref*. Without: the published row, else the
        most recently updated candidate. ``None`` if no visible row
        matches.
    """
    adr, ref = address.adr, address.ref
    if ref is not None:
        candidate = store.get_candidate(adr, ref, visibility=visibility)
        if candidate is not None:
            return candidate
        published = store.get_published(adr, visibility=visibility)
        return published if published and published.ref == ref else None
    published = store.get_published(adr, visibility=visibility)
    if published is not None:
        return published
    rows = store.list_records(adr, visibility=visibility)
    return max(rows, key=lambda row: (row.updated_at, row.ref), default=None)


def require_record(
    store: CatalogStore, address: RecordAddress, *, visibility: Visibility
) -> StoredRecord:
    """
    Find the row of an ADR to show, diff or decide, or answer 404.

    An unknown UUID, an unknown namespace and a row the caller may not
    see get the same code and message form, so the answer never tells
    them apart.

    :param store: Store of the caller's unit of work.
    :param address: The ADR and optional ref.
    :param visibility: What the caller may see.
    :returns: The row (see :func:`find_record`).
    :raises UnknownOrHiddenError: ``record_not_found`` if no visible
        row matches.
    """
    record = find_record(store, address, visibility=visibility)
    if record is None:
        where = f" at ref {address.ref!r}" if address.ref is not None else ""
        raise UnknownOrHiddenError(
            f"record {address.adr}{where} not found", code="record_not_found"
        )
    return record
