"""
Bring the published records of a source in line with its files.

A runner delivers all present files of a source (:mod:`app.spaces.runners`).
:func:`sync_source` then compares them with the stored rows: files that
have not changed are left alone, new and changed ones go through
:mod:`app.services.ingest`, and records whose file is gone are deleted.
Approvals belong to the ADR and its content, so they are never touched.

**Who holds a UUID.** A UUID is unique across the sources of a space:

1. The file that is indexed under a UUID keeps it as long as it is there
   and carries it.
2. When that file is gone, or carries another UUID now, a changed file of
   the same sync takes the record over, by project and path: this is how a
   moved file keeps its record.
3. If none does, a file that has been waiting with the same UUID takes the
   record over; the order of the sources, then project and path decide.
4. Any other file with a UUID that is held is listed as not indexed.

A document that fails to be processed never breaks the sync of the others:
its record stays as it was, and the next sync tries again. What is wrong
is returned as :class:`SyncProblem` for the managers of the space.
"""

import hashlib
import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from app.domain.issues import Issue, IssueCode, error
from app.domain.visibility import Visibility
from app.services.ingest import (
    IncomingDocument,
    PreparedDocument,
    ingest_document,
    not_indexed_entry,
    prepare_document,
    queue_document,
)
from app.storage.port import (
    CatalogStore,
    ChangeTokenEntry,
    IntakeKind,
    Location,
    NotIndexedEntry,
    NotIndexedKey,
    RecordState,
)

__all__ = ["Documents", "SyncProblem", "change_token", "sync_source"]

logger = logging.getLogger(__name__)

#: Reads the present documents of a source, by project and path.
type Documents = Callable[[uuid.UUID], Iterable[IncomingDocument]]


@dataclass(frozen=True, slots=True)
class SyncProblem:
    """
    A file that needs the attention of the managers.

    :param code: Stable code.
    :param message: What is wrong.
    :param subject: The file: project and path.
    """

    code: str
    message: str
    subject: str


def change_token(*parts: str) -> str:
    """
    Sum up everything about a file that its record shows.

    :param parts: Hash of the content, link, author and ref.
    :returns: A value that changes with any of them.
    """
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


@dataclass(slots=True)
class _Sync:
    """
    The state of one sync.

    :param store: Store of the unit of work, with the space locked.
    :param source_id: The source.
    :param space: Its space.
    :param documents: Reads the documents of any source of the space.
    :param rows: The published rows of the source by location.
    :param listed: The not-indexed files of the source by location.
    :param present: Where the source has a file.
    :param kept: Entries of the not-indexed list that still apply.
    :param indexed: Files that were indexed by this sync.
    :param problems: What the managers should know.
    """

    store: CatalogStore
    source_id: uuid.UUID
    space: str
    documents: Documents
    rows: dict[Location, ChangeTokenEntry]
    listed: dict[NotIndexedKey, NotIndexedEntry]
    present: set[Location] = field(default_factory=set)
    kept: set[NotIndexedKey] = field(default_factory=set)
    indexed: list[Location] = field(default_factory=list)
    problems: list[SyncProblem] = field(default_factory=list)

    @property
    def visibility(self) -> Visibility:
        """
        What the sync reads: everything of its space.

        :returns: The visibility.
        """
        return Visibility.internal([self.space])

    def changed(self) -> list[PreparedDocument]:
        """
        Read the files, and parse those that are new or have changed.

        :returns: The parsed documents in their order.
        """
        found = []
        for document in self.documents(self.source_id):
            location = document.key.location
            self.present.add(location)
            row, entry = self.rows.get(location), self.listed.get(document.key)
            if entry and entry.change_token == document.change_token:
                self.kept.add(document.key)
                self.report(document.key, entry.reasons)
            elif not (row and row.change_token == document.change_token):
                prepared = self.prepare(document)
                if prepared is not None:
                    found.append(prepared)
        return found

    def prepare(self, document: IncomingDocument) -> PreparedDocument | None:
        """
        Parse one document.

        :param document: The document.
        :returns: The result, or ``None`` if the program failed.
        """
        try:
            return prepare_document(document)
        except Exception:
            self.failed(document.key)
            return None

    def failed(self, key: NotIndexedKey) -> None:
        """
        Report a document that could not be processed (in an except block).

        :param key: Where the document is.
        """
        logger.exception("could not process %s", key.location)
        self.kept.add(key)
        self.problems.append(
            SyncProblem(
                "document_failed",
                "Adriano could not process this file; its record was not "
                "changed",
                f"{key.project}/{key.path}",
            )
        )

    def report(self, key: NotIndexedKey, reasons: Iterable[Issue]) -> None:
        """
        Report a file that is not indexed.

        :param key: Where the file is.
        :param reasons: Why.
        """
        self.problems.extend(
            SyncProblem(r.code.value, r.message, f"{key.project}/{key.path}")
            for r in reasons
        )

    def released(
        self, changed: Iterable[PreparedDocument]
    ) -> dict[uuid.UUID, ChangeTokenEntry]:
        """
        Find the rows whose file is gone or carries another UUID now.

        :param changed: The parsed documents.
        :returns: The rows by UUID.
        """
        carried = {d.document.key.location: d.parsed.adr_uuid for d in changed}
        return {
            row.adr_uuid: row
            for location, row in self.rows.items()
            if location not in self.present
            or carried.get(location, row.adr_uuid) != row.adr_uuid
        }

    def ingest(self, prepared: PreparedDocument) -> bool:
        """
        Index a document that may hold its UUID.

        :param prepared: The parsed document.
        :returns: Whether it worked.
        """
        try:
            with self.store.savepoint():
                ingest_document(self.store, prepared, RecordState.PUBLISHED)
        except Exception:
            self.failed(prepared.document.key)
            return False
        self.indexed.append(prepared.document.key.location)
        return True

    def queue(
        self, prepared: PreparedDocument, holder: uuid.UUID | None = None
    ) -> None:
        """
        List a document as not indexed.

        :param prepared: The parsed document.
        :param holder: The UUID it carries, if another file holds it.
        """
        reasons = prepared.reasons
        if holder is not None:
            reasons = (
                error(
                    IssueCode.DUPLICATE_UUID,
                    f"UUID {holder} is already held by another file",
                ),
            )
        entry = not_indexed_entry(
            prepared, IntakeKind.SYNC, reasons=reasons, holder_uuid=holder
        )
        try:
            with self.store.savepoint():
                queue_document(self.store, prepared, entry)
        except Exception:
            self.failed(entry.key)
            return
        self.kept.add(entry.key)
        self.report(entry.key, reasons)

    def apply(self, changed: list[PreparedDocument]) -> None:
        """
        Write the changed documents and settle the released rows.

        :param changed: The parsed documents.
        """
        released = self.released(changed)
        uuids = {d.parsed.adr_uuid for d in changed if d.parsed.adr_uuid}
        entries = self.store.list_published_entries(
            self.space, uuids, visibility=self.visibility
        )
        holders = {entry.adr_uuid: entry.location for entry in entries}
        for prepared in changed:
            adr_uuid = prepared.parsed.adr_uuid
            here = prepared.document.key.location
            if adr_uuid is None:
                self.queue(prepared)
            elif adr_uuid in released or holders.get(adr_uuid, here) == here:
                released.pop(adr_uuid, None)
                if self.ingest(prepared):
                    holders[adr_uuid] = here
            else:
                self.queue(prepared, adr_uuid)
        waiting = self.waiting(released)
        self.store.delete_published(
            [
                row
                for adr_uuid, row in released.items()
                if not any(map(self.promote, waiting.get(adr_uuid, ())))
            ]
        )

    def waiting(
        self, released: Iterable[uuid.UUID]
    ) -> dict[uuid.UUID, list[NotIndexedEntry]]:
        """
        Find the files of other sources that wait for released UUIDs.

        :param released: The UUIDs.
        :returns: The files by UUID, in the order of the sources.
        """
        wanted = set(released)
        if not wanted:
            return {}
        order = [
            source.id
            for source in self.store.list_sources(visibility=self.visibility)
        ]
        found: dict[uuid.UUID, list[NotIndexedEntry]] = {}
        entries = self.store.list_not_indexed(
            origin=IntakeKind.SYNC, visibility=self.visibility
        )
        for entry in sorted(
            entries, key=lambda e: (order.index(e.key.source_id), e.key)
        ):
            if (
                entry.holder_uuid in wanted
                and entry.key.source_id != self.source_id
            ):
                found.setdefault(entry.holder_uuid, []).append(entry)
        return found

    def promote(self, entry: NotIndexedEntry) -> bool:
        """
        Index a waiting file of another source.

        :param entry: Its entry in the not-indexed list.
        :returns: Whether it holds the UUID now.
        """
        for document in self.documents(entry.key.source_id):
            if document.key != entry.key:
                continue
            prepared = self.prepare(document)
            if (
                prepared is None
                or prepared.parsed.adr_uuid != entry.holder_uuid
                or not self.ingest(prepared)
            ):
                return False
            self.store.delete_not_indexed([entry.key])
            return True
        return False


def sync_source(
    store: CatalogStore, source_id: uuid.UUID, space: str, documents: Documents
) -> list[SyncProblem]:
    """
    Bring the published records of a source in line with its files.

    :param store: Store of the unit of work that made the files present.
    :param source_id: The source that was read.
    :param space: Short name of its space.
    :param documents: Reads the present documents of a source.
    :returns: What the managers of the space should know.
    """
    store.lock_space(space)
    visibility = Visibility.internal([space])
    entries = store.list_not_indexed(
        origin=IntakeKind.SYNC, visibility=visibility
    )
    sync = _Sync(
        store=store,
        source_id=source_id,
        space=space,
        documents=documents,
        rows={r.location: r for r in store.list_change_tokens(source_id)},
        listed={e.key: e for e in entries if e.key.source_id == source_id},
    )
    changed = sync.changed()
    sync.apply(changed)
    store.delete_not_indexed(sync.listed.keys() - sync.kept)
    store.clear_pushed_at(sync.indexed)
    logger.info(
        "source synced: %d files, %d indexed, %d problems",
        len(sync.present),
        len(sync.indexed),
        len(sync.problems),
        extra={"purveyor.source.id": str(source_id)},
    )
    return sync.problems
