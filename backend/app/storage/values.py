"""
Value types crossing the storage port.

Plain frozen dataclasses and enums, independent of any ORM. Import them
through :mod:`app.storage.port`, which re-exports everything here.
The search, approval, source and not-indexed values live in
:mod:`app.storage.search_values`, :mod:`app.storage.approval_values`,
:mod:`app.storage.source_values` and :mod:`app.storage.queue_values`.
"""

import datetime
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from app.domain.frontmatter import JsonValue
from app.domain.identity import AdrId
from app.domain.issues import Issue
from app.domain.values import Links, RecordKind, TitleSource
from app.storage.errata_values import StoredErratum

#: Upper bound for ``page_size`` in
#: :meth:`app.storage.port.CatalogStore.search`.
MAX_PAGE_SIZE = 50

type JsonObject = Mapping[str, JsonValue]


class RecordState(StrEnum):
    """Lifecycle state of a stored record row."""

    PUBLISHED = "published"
    CANDIDATE = "candidate"


class IntakeKind(StrEnum):
    """How content entered the catalog: by a sync or pushed by CI."""

    SYNC = "sync"
    PUSH = "push"


class SearchSort(StrEnum):
    """
    Result order of :meth:`app.storage.port.CatalogStore.search`.

    Every order ends with the lower-cased title and the row key
    (space, ADR UUID, state, ref), so pages are stable even when
    the leading key ties.

    - ``relevance``: text rank, best first; without a text query it
      is the same as ``title``.
    - ``title``: lower-cased title A-Z.
    - ``recent``: ``record.updated_at`` (when the content digest last
      changed), newest first.
    """

    RELEVANCE = "relevance"
    TITLE = "title"
    RECENT = "recent"


@dataclass(frozen=True, slots=True, kw_only=True)
class Revision:
    """
    An immutable, content-addressed snapshot.

    :param digest: Digest string (``sha256-v1:...``).
    :param content: Canonical text content.
    :param created_at: When the snapshot was first stored.
    """

    digest: str
    content: str
    created_at: datetime.datetime


@dataclass(frozen=True, slots=True, order=True)
class Location:
    """
    Where a file lives: source, project and path.

    An attribute of an ADR, never its identity (that is the space
    and the UUID, :class:`~app.domain.identity.AdrId`).

    :param source_id: Id of the source.
    :param project: Project path.
    :param path: File path inside the project.
    """

    source_id: uuid.UUID
    project: str
    path: str

    def __str__(self) -> str:
        """
        Render the location for messages and logs.

        :returns: ``<source_id>/<project>/<path>``.
        """
        return f"{self.source_id}/{self.project}/{self.path}"


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordWrite:
    """
    Everything ingest writes for one record row.

    The revision for :attr:`digest` must have been stored first
    (:meth:`app.storage.port.CatalogStore.put_revision`).

    :param source_id: Source the content comes from.
    :param space: Space of that source.
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref the content came from.
    :param adr_uuid: Authored UUID; with :attr:`space` the identity
        of the ADR (:attr:`id`).
    :param digest: Digest string of the current content.
    :param change_token: Hash of the synced file (``None`` for pushes).
    :param metadata: Parsed frontmatter.
    :param title: Display title.
    :param title_source: Where the title came from.
    :param decision_date: Displayed decision date.
    :param decision_date_inferred: Whether the date is only inferred from
        the filename.
    :param record_kind: Decision or erratum.
    :param draft: Whether the content is a draft (``draft: true``).
    :param links: Validated outbound links.
    :param rendered_html: Sanitized HTML rendering of the body.
    :param issues: Validation issues.
    :param source_url: Link to the content at the source, if any.
    :param author: Push or commit author, if known.
    :param erratum: Rendered erratum content; ``None`` for decisions.
    """

    source_id: uuid.UUID
    space: str
    project: str
    path: str
    ref: str
    adr_uuid: uuid.UUID
    digest: str
    change_token: str | None
    metadata: JsonObject
    title: str
    title_source: TitleSource
    decision_date: datetime.date | None
    decision_date_inferred: bool
    record_kind: RecordKind
    draft: bool
    links: Links
    rendered_html: str
    issues: tuple[Issue, ...]
    source_url: str | None = None
    author: str | None = None
    erratum: StoredErratum | None = None

    @property
    def id(self) -> AdrId:
        """
        The identity of the row's ADR.

        :returns: ``(space, adr_uuid)``.
        """
        return AdrId(self.space, self.adr_uuid)

    @property
    def location(self) -> Location:
        """
        Where the content of this row lives.

        :returns: ``(source_id, project, path)``.
        """
        return Location(self.source_id, self.project, self.path)


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredRecord(RecordWrite):
    """
    A stored record row.

    Keyed by ``(space, adr_uuid)`` (published) or
    ``(space, adr_uuid, ref)`` (candidate).

    :param kind: Published or candidate.
    :param source: Name of the source.
    :param previous_digest: Digest before the latest content change.
    :param first_seen_at: When the row was created (kept by moves).
    :param updated_at: When the content digest last changed.
    :param last_seen_at: When ingest last wrote the row.
    """

    kind: RecordState
    source: str
    previous_digest: str | None
    first_seen_at: datetime.datetime
    updated_at: datetime.datetime
    last_seen_at: datetime.datetime

    def is_row(self, other: StoredRecord) -> bool:
        """
        Tell whether *other* is this very row (same ADR, state, ref).

        :param other: Another stored row.
        :returns: ``True`` for the same key.
        """
        return (self.id, self.kind, self.ref) == (
            other.id,
            other.kind,
            other.ref,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ErratumRow:
    """
    One erratum row (published or candidate) correcting a decision.

    :param kind: Published or candidate.
    :param source_id: Id of the source.
    :param source: Name of the source.
    :param space: Space of the erratum (and of the decision it
        corrects).
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref of the content.
    :param adr_uuid: The erratum's own UUID.
    :param digest: Current digest.
    :param title: Display title.
    :param erratum: Stored content; ``None`` only for a row whose
        content could not be parsed as an erratum.
    :param updated_at: When the content digest last changed.
    :param issues: Validation issues.
    :param draft: Whether the erratum is a draft.
    """

    kind: RecordState
    source_id: uuid.UUID
    source: str
    space: str
    project: str
    path: str
    ref: str
    adr_uuid: uuid.UUID
    digest: str
    title: str
    erratum: StoredErratum | None
    updated_at: datetime.datetime
    issues: tuple[Issue, ...]
    draft: bool

    @property
    def id(self) -> AdrId:
        """
        The identity of the erratum.

        :returns: ``(space, adr_uuid)``.
        """
        return AdrId(self.space, self.adr_uuid)


@dataclass(frozen=True, slots=True, kw_only=True)
class UpsertResult:
    """
    Outcome of a record upsert.

    :param created: ``True`` if a new row was inserted.
    :param digest_changed: ``True`` if an existing row got new content.
    :param previous_digest: The row's previous digest, if any.
    :param moved: ``True`` if an existing published row got a new
        location (source, project or path).
    """

    created: bool
    digest_changed: bool
    previous_digest: str | None
    moved: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeTokenEntry:
    """
    Location and change state of one published ADR.

    :param space: Space of the ADR (and of its source).
    :param adr_uuid: UUID of the ADR.
    :param source_id: Source the file comes from.
    :param project: Project path.
    :param path: File path inside the project.
    :param change_token: Hash of the synced file, if known.
    :param digest: Current digest.
    """

    space: str
    adr_uuid: uuid.UUID
    source_id: uuid.UUID
    project: str
    path: str
    change_token: str | None
    digest: str

    @property
    def id(self) -> AdrId:
        """
        The identity of the ADR.

        :returns: ``(space, adr_uuid)``.
        """
        return AdrId(self.space, self.adr_uuid)

    @property
    def location(self) -> Location:
        """
        Where the ADR's file lives.

        :returns: ``(source_id, project, path)``.
        """
        return Location(self.source_id, self.project, self.path)
