"""
Value types crossing the storage port.

Plain frozen dataclasses and enums, independent of any ORM. Import them
through :mod:`app.storage.port`, which re-exports everything here.
The search, approval and intake-run values live in
:mod:`app.storage.search_values`, :mod:`app.storage.approval_values` and
:mod:`app.storage.intake_values`.

Public API:

- enums :class:`RecordState`, :class:`PollStatus`, :class:`IntakeKind`,
  :class:`IntakeStatus`, :class:`SearchSort`; constant
  :data:`MAX_PAGE_SIZE`; alias :data:`JsonObject`
- values :class:`RegistrationConfig`, :class:`Registration`,
  :class:`Revision`, :class:`Location`, :class:`RecordWrite`,
  :class:`StoredRecord`, :class:`ErratumRow`, :class:`UpsertResult`,
  :class:`ChangeTokenEntry`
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


class PollStatus(StrEnum):
    """Outcome of the latest poll of a registration."""

    NEVER = "never"
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"
    DISABLED = "disabled"


class IntakeKind(StrEnum):
    """How content entered the catalog."""

    POLL = "poll"
    PUSH = "push"


class IntakeStatus(StrEnum):
    """Status of one intake run."""

    RUNNING = "running"
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"


class SearchSort(StrEnum):
    """
    Result order of :meth:`app.storage.port.CatalogStore.search`.

    Every order ends with the lower-cased title and the row key
    (namespace, ADR UUID, state, ref), so pages are stable even when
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
class RegistrationConfig:
    """
    One source registration as read from ``catalog.yaml``.

    :param id: Stable registration id.
    :param namespace: Namespace of the registration. Fixed once stored:
        a sync never moves a stored registration to another one.
    :param type: Source type (``filesystem`` or ``gitlab``).
    :param config: Type-specific settings, secrets excluded.
    :param enabled: ``False`` when the entry is invalid.
    :param config_error: Readable reason why the entry is invalid.
    """

    id: str
    namespace: str
    type: str
    config: JsonObject
    enabled: bool = True
    config_error: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Registration:
    """
    A stored source registration with its poll status.

    :param id: Stable registration id.
    :param namespace: Namespace of the registration.
    :param type: Source type.
    :param config: Type-specific settings, secrets excluded.
    :param enabled: Whether the registration may be polled / pushed to.
    :param config_error: Why the registration is disabled, if invalid.
    :param last_attempt_at: Start of the latest poll attempt.
    :param last_success_at: Start of the latest fully successful poll.
    :param last_status: Outcome of the latest poll.
    :param last_error: Error details of the latest poll, if any.
    """

    id: str
    namespace: str
    type: str
    config: JsonObject
    enabled: bool
    config_error: str | None
    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: PollStatus
    last_error: JsonValue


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
    Where a file lives: registration, project and path.

    An attribute of an ADR, never its identity (that is the namespace
    and the UUID, :class:`~app.domain.identity.AdrId`).

    :param source_id: Registration id.
    :param project: Project path.
    :param path: File path inside the project.
    """

    source_id: str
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

    :param source_id: Registration the content comes from.
    :param namespace: Namespace of that registration.
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref the content came from.
    :param adr_uuid: Authored UUID; with :attr:`namespace` the identity
        of the ADR (:attr:`id`).
    :param digest: Digest string of the current content.
    :param change_token: Source change token (``None`` for pushes).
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

    source_id: str
    namespace: str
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

        :returns: ``(namespace, adr_uuid)``.
        """
        return AdrId(self.namespace, self.adr_uuid)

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

    Keyed by ``(namespace, adr_uuid)`` (published) or
    ``(namespace, adr_uuid, ref)`` (candidate).

    :param kind: Published or candidate.
    :param previous_digest: Digest before the latest content change.
    :param first_seen_at: When the row was created (kept by moves).
    :param updated_at: When the content digest last changed.
    :param last_seen_at: When ingest last wrote the row.
    """

    kind: RecordState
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
    :param source_id: Registration id.
    :param namespace: Namespace of the erratum (and of the decision it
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
    source_id: str
    namespace: str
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

        :returns: ``(namespace, adr_uuid)``.
        """
        return AdrId(self.namespace, self.adr_uuid)


@dataclass(frozen=True, slots=True, kw_only=True)
class UpsertResult:
    """
    Outcome of a record upsert.

    :param created: ``True`` if a new row was inserted.
    :param digest_changed: ``True`` if an existing row got new content.
    :param previous_digest: The row's previous digest, if any.
    :param moved: ``True`` if an existing published row got a new
        location (registration, project or path).
    """

    created: bool
    digest_changed: bool
    previous_digest: str | None
    moved: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeTokenEntry:
    """
    Location and change state of one published ADR.

    :param namespace: Namespace of the ADR (and of its registration).
    :param adr_uuid: UUID of the ADR.
    :param source_id: Registration the file comes from.
    :param project: Project path.
    :param path: File path inside the project.
    :param change_token: Source change token, if known.
    :param digest: Current digest.
    """

    namespace: str
    adr_uuid: uuid.UUID
    source_id: str
    project: str
    path: str
    change_token: str | None
    digest: str

    @property
    def id(self) -> AdrId:
        """
        The identity of the ADR.

        :returns: ``(namespace, adr_uuid)``.
        """
        return AdrId(self.namespace, self.adr_uuid)

    @property
    def location(self) -> Location:
        """
        Where the ADR's file lives.

        :returns: ``(source_id, project, path)``.
        """
        return Location(self.source_id, self.project, self.path)
