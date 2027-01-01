"""
Revisions and the published and candidate records.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`RecordStore` only to compose
the store; services depend on :mod:`app.storage.port`.

Every read takes the caller's :class:`~app.domain.visibility.Visibility`
(see :mod:`app.storage.port`), except :meth:`RecordStore.get_revision`
(content-addressed: callers only pass digests of rows they can see) and
:meth:`RecordStore.list_change_tokens` (write side, scoped by one
source).
"""

import uuid
from collections.abc import Collection
from typing import Protocol

from app.domain.identity import AdrId
from app.domain.relationships import HiddenLink, RecordSummary
from app.domain.visibility import Visibility
from app.storage.values import (
    ChangeTokenEntry,
    ErratumRow,
    RecordWrite,
    Revision,
    StoredRecord,
    UpsertResult,
)


class RecordStore(Protocol):
    """Revisions and the published and candidate records."""

    def put_revision(self, digest: str, content: str) -> bool:
        """
        Store a snapshot unless it exists (snapshots are immutable).

        :param digest: Digest string.
        :param content: Canonical text content.
        :returns: ``True`` if it was newly stored.
        """
        ...

    def get_revision(self, digest: str) -> Revision | None:
        """
        Fetch a snapshot.

        Not filtered by visibility: a snapshot is shared by digest, and
        callers pass only digests taken from rows they can see.

        :param digest: Digest string.
        :returns: The snapshot, or ``None``.
        """
        ...

    def lock_space(self, space: str) -> None:
        """
        Take the lock for writing the rows of a space.

        Held until the unit of work ends. A UUID is unique across the
        sources of a space, so whoever decides which file holds one, a
        sync or a push, must not interleave with another of the same
        space.

        :param space: Short name of the space.
        """
        ...

    def upsert_published(self, record: RecordWrite) -> UpsertResult:
        """
        Insert or replace the published row of an ADR.

        Keyed by ``(space, adr_uuid)``: an existing row is updated
        in place, including its location (a move keeps
        ``first_seen_at``, digest history and approvals). Deciding
        *whether* a file may hold the UUID is the caller's job (the
        holder rule of :mod:`app.services.sync`).

        :param record: Row content.
        :returns: The outcome.
        """
        ...

    def upsert_candidate(self, record: RecordWrite) -> UpsertResult:
        """
        Insert or replace a candidate row.

        Keyed by ``(space, adr_uuid, ref)``.

        :param record: Row content.
        :returns: The outcome.
        """
        ...

    def create_candidate(self, record: RecordWrite) -> UpsertResult:
        """
        Insert a candidate row only if its key is free.

        :param record: Row content.
        :returns: The outcome (always ``created``).
        :raises app.errors.CandidateExistsError: If the candidate
            ``(space, adr_uuid, ref)`` exists.
        """
        ...

    def get_published(
        self, adr: AdrId, *, visibility: Visibility
    ) -> StoredRecord | None:
        """
        Fetch the published row of an ADR.

        :param adr: The ADR's identity.
        :param visibility: What the caller may see.
        :returns: The row, or ``None`` (also for an unknown or hidden
            space).
        """
        ...

    def get_candidate(
        self, adr: AdrId, ref: str, *, visibility: Visibility
    ) -> StoredRecord | None:
        """
        Fetch one candidate row.

        :param adr: The ADR's identity.
        :param ref: The candidate's ref.
        :param visibility: What the caller may see.
        :returns: The row, or ``None`` (also when it is hidden).
        """
        ...

    def list_records(
        self, adr: AdrId, *, visibility: Visibility
    ) -> list[StoredRecord]:
        """
        List every row (published and candidates) of an ADR.

        :param adr: The ADR's identity.
        :param visibility: What the caller may see.
        :returns: The visible rows, published first, then candidates by
            ref.
        """
        ...

    def list_change_tokens(
        self, source_id: uuid.UUID
    ) -> list[ChangeTokenEntry]:
        """
        List the published files of a source with their hashes.

        Not filtered by visibility: only the sync of that source calls
        it (write side).

        :param source_id: Id of the source.
        :returns: Entries ordered by project and path.
        """
        ...

    def list_published_entries(
        self,
        space: str,
        uuids: Collection[uuid.UUID],
        *,
        visibility: Visibility,
    ) -> list[ChangeTokenEntry]:
        """
        List where the published rows of some UUIDs of a space live.

        Any source of the space; rows of the same UUIDs in
        other spaces are other ADRs and are not returned.

        :param space: The space.
        :param uuids: ADR UUIDs.
        :param visibility: What the caller may see.
        :returns: One entry per UUID that has a visible published row.
        """
        ...

    def delete_published(self, entries: Collection[ChangeTokenEntry]) -> int:
        """
        Delete published rows whose file is gone. Candidates are kept.

        A row is deleted only if it still lives at the entry's location,
        so a row that moved in the meantime survives.

        :param entries: Identities with their expected locations.
        :returns: Number of deleted rows.
        """
        ...

    def list_relationship_candidates(
        self,
        self_id: AdrId,
        link_targets: Collection[AdrId],
        *,
        visibility: Visibility,
    ) -> tuple[list[RecordSummary], list[HiddenLink]]:
        """
        List published rows that can affect one record's relationships.

        See
        :func:`app.storage.postgres.record_listings.list_relationship_candidates`
        for exactly which rows this returns. Published rows of
        spaces hidden by *visibility* that update or obsolete
        *self_id* are listed as placeholders, so they are returned as
        well, but apart and only as those links
        (:class:`~app.domain.relationships.HiddenLink`): their
        space, the link type and their draft flag, without any
        identity. Nothing else of a hidden row leaves the store.

        :param self_id: The viewed record's own identity.
        :param link_targets: Targets of the viewed record's own
            ``updates``, ``obsoletes`` and ``corrects`` links.
        :param visibility: What the caller may see.
        :returns: One summary per matching visible published ADR, and
            the links of the hidden linkers to *self_id*.
        """
        ...

    def list_errata_for(
        self, target: AdrId, *, visibility: Visibility
    ) -> list[ErratumRow]:
        """
        List the erratum rows whose ``corrects`` link is *target*.

        Includes published rows and candidates (proposed errata), from
        every source and project of the target's space.
        Decisions are never returned.

        :param target: Identity of the corrected decision.
        :param visibility: What the caller may see.
        :returns: The visible rows, published rows first, then by
            project, path, ref and UUID.
        """
        ...

    def published_titles(
        self, ids: Collection[AdrId], *, visibility: Visibility
    ) -> dict[AdrId, str]:
        """
        Look up the titles of the published rows of some ADRs.

        One query for a whole set (link targets of a detail page,
        erratum targets of a search page).

        :param ids: ADR identities.
        :param visibility: What the caller may see.
        :returns: Title by identity, for ADRs with a visible published
            row.
        """
        ...
