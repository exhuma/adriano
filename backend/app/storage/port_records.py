"""
Revisions and the published and candidate records.

Part of the :class:`app.storage.port.CatalogStore` protocol, split by
concern to keep modules small. Import :class:`RecordStore` only to compose
the store; services depend on :mod:`app.storage.port`.

Every read takes the caller's :class:`~app.domain.visibility.Visibility`
(see :mod:`app.storage.port`), except :meth:`RecordStore.get_revision`
(content-addressed: callers only pass digests of rows they can see) and
:meth:`RecordStore.list_change_tokens` (write side, scoped by one
registration).

Public API: :class:`RecordStore`.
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

    def lock_published(self, namespace: str) -> None:
        """
        Take the namespace-wide lock for writing published rows.

        Held until the unit of work ends. A UUID is unique across the
        registrations of a namespace, so a poll that decides who holds
        a UUID (and moves rows between registrations) must not
        interleave with the poll of another registration of the same
        namespace; other namespaces, candidates and pushes do not need
        it.

        :param namespace: The namespace of the polled registration.
        """
        ...

    def upsert_published(self, record: RecordWrite) -> UpsertResult:
        """
        Insert or replace the published row of an ADR.

        Keyed by ``(namespace, adr_uuid)``: an existing row is updated
        in place, including its location (a move keeps
        ``first_seen_at``, digest history and approvals). Deciding
        *whether* a file may hold the UUID is the caller's job (the
        holder rule of :mod:`app.services.poll_apply`).

        :param record: Row content.
        :returns: The outcome.
        """
        ...

    def upsert_candidate(self, record: RecordWrite) -> UpsertResult:
        """
        Insert or replace a candidate row.

        Keyed by ``(namespace, adr_uuid, ref)``.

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
            ``(namespace, adr_uuid, ref)`` exists.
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
            namespace).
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
        self, source_id: str, project: str | None = None
    ) -> list[ChangeTokenEntry]:
        """
        List the published files of a registration with their tokens.

        Listings know paths before content is fetched, so change
        detection looks up by location; the row it maps to is keyed by
        :attr:`ChangeTokenEntry.id`. Not filtered by visibility: only
        the poll of that registration calls it (write side).

        :param source_id: Registration id.
        :param project: Restrict to one project; ``None`` means all.
        :returns: Entries ordered by project and path.
        """
        ...

    def list_published_entries(
        self,
        namespace: str,
        uuids: Collection[uuid.UUID],
        *,
        visibility: Visibility,
    ) -> list[ChangeTokenEntry]:
        """
        List where the published rows of some UUIDs of a namespace live.

        Any registration of the namespace; rows of the same UUIDs in
        other namespaces are other ADRs and are not returned.

        :param namespace: The namespace.
        :param uuids: ADR UUIDs.
        :param visibility: What the caller may see.
        :returns: One entry per UUID that has a visible published row.
        """
        ...

    def set_change_token(
        self, entry: ChangeTokenEntry, change_token: str | None
    ) -> bool:
        """
        Rewrite the change token of an unchanged published file.

        Only touches the row if it still lives at the entry's location.

        :param entry: The stored entry (identity and location).
        :param change_token: The new token.
        :returns: ``True`` if a row was updated.
        """
        ...

    def delete_published(self, entries: Collection[ChangeTokenEntry]) -> int:
        """
        Delete published rows (reconciliation). Candidates are kept.

        A row is deleted only if it still lives at the entry's location,
        so a row another registration moved in the meantime survives.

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
        namespaces hidden by *visibility* that update or obsolete
        *self_id* change its display status, so they are returned as
        well, but apart and only as those links
        (:class:`~app.domain.relationships.HiddenLink`): their
        namespace, the link type and their draft flag, without any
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
        every registration and project of the target's namespace.
        Decisions are never returned.

        :param target: Identity of the corrected decision.
        :param visibility: What the caller may see.
        :returns: The visible rows, published rows first, then by
            source, project, path, ref and UUID.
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
