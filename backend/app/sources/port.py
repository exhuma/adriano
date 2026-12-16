"""
Provider-neutral port between polling and the source adapters.

A :class:`SourceAdapter` reads the published ref of one source
registration. Everything crossing the port is provider-neutral: project
id/path, file path, change token, content bytes, source URL, author and
ref. Pagination, API formats, scopes and credentials stay inside the
adapter module.

Polling drives an adapter in three steps:

1. :meth:`SourceAdapter.list_projects` -- the in-scope projects with the
   resolved published ref of each. ``complete=False`` means the listing
   may miss projects; polling then deletes nothing. A problem scoped to
   one known project is a :class:`ProjectIssue` instead: polling keeps
   that project's records and still reconciles every other project.
2. :meth:`SourceAdapter.list_documents` -- the ADR files of one project
   under the registration ``path`` with their change tokens. The adapter
   receives the stored tokens and marks each document ``changed`` or
   not; polling fetches only changed documents. ``complete=False`` means
   files may be missing; polling then deletes nothing in that project.
3. :meth:`SourceAdapter.fetch` -- the exact bytes of one changed file.

Change tokens are opaque strings chosen by the adapter (for example
``mtime_ns:size`` or a blob id). A document reported with
``changed=False`` but a token different from the stored one keeps its
content; polling only rewrites the stored token. Adapters may use that
to carry project-level state (such as a branch head) in the token.

Adapters raise :class:`SourceError` subclasses for source problems;
messages must be actionable and must never contain secrets.

Public API: :class:`SourceProject`, :class:`ProjectListing`,
:class:`SourceDocument`, :class:`DocumentListing`,
:class:`FetchedDocument`, :class:`ProjectIssueCode`,
:data:`KEEP_RECORDS`, :class:`ProjectIssue`, :class:`SourceAdapter`,
:class:`SourceError`,
:class:`ConfigErrorCode`, :class:`SourceConfigError`,
:class:`SourceUnavailableError`,
:class:`SourceAccessError`, :class:`SourceNotFoundError`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.errors import AdrianoError


class SourceError(AdrianoError):
    """A source could not be read; prior content must be preserved."""


class SourceSecretMissingError(SourceError):
    """
    A secret the source needs is not set in this process.

    The poll fails with the problem code ``token_env_missing``; the
    registration stays enabled, so push intake keeps working.

    :param env_name: Name of the missing environment variable (the
        value is never part of the message).
    """

    def __init__(self, env_name: str) -> None:
        """
        Store the message and the stable code.

        :param env_name: Name of the missing environment variable.
        """
        super().__init__(
            f"environment variable {env_name} is not set or empty",
            code="token_env_missing",
        )


class ConfigErrorCode(StrEnum):
    """
    Stable, machine-readable reason why a registration is disabled.

    The readable ``config_error`` text stays the detailed explanation;
    the code lets the UI show plain-language copy.

    - ``invalid_settings`` -- a field of the entry, its type-specific
      options or its ``scope`` failed validation (missing, wrong type,
      bad URL, unknown key, ...).
    - ``unknown_type`` -- the ``type`` is not a known source type.
    - ``type_unavailable`` -- the type is known but has no adapter in
      this build.
    - ``invalid_published_ref`` -- ``published_ref`` is not usable for
      the type.
    - ``removed_from_config`` -- the registration is stored but no
      longer in ``catalog.yaml``.
    - ``namespace_changed`` -- ``catalog.yaml`` gives a stored
      registration another namespace; it keeps the stored one and is
      disabled until it gets a new id.
    - ``other`` -- any other configuration error.
    """

    INVALID_SETTINGS = "invalid_settings"
    UNKNOWN_TYPE = "unknown_type"
    TYPE_UNAVAILABLE = "type_unavailable"
    INVALID_PUBLISHED_REF = "invalid_published_ref"
    REMOVED_FROM_CONFIG = "removed_from_config"
    NAMESPACE_CHANGED = "namespace_changed"
    OTHER = "other"


class SourceConfigError(SourceError):
    """
    Type-specific registration settings are invalid.

    :param message: Readable, secret-free description.
    :param config_code: Stable reason code (:class:`ConfigErrorCode`).
    """

    def __init__(
        self,
        message: str,
        *,
        config_code: ConfigErrorCode = ConfigErrorCode.OTHER,
    ) -> None:
        """
        Store the message and its stable reason code.

        :param message: Readable, secret-free description.
        :param config_code: Stable reason code.
        """
        super().__init__(message, code=config_code.value)
        self.config_code = config_code


class SourceUnavailableError(SourceError):
    """The source is temporarily unreachable (network, timeout, 5xx)."""


class SourceAccessError(SourceError):
    """The source refused access (bad or insufficient credentials)."""


class SourceNotFoundError(SourceError):
    """A configured root, project or path does not exist at the source."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceProject:
    """
    One in-scope project (repository or directory) of a registration.

    :param id: Adapter-internal stable id (opaque to polling).
    :param path: Project path stored as the record ``project``.
    :param ref: Resolved published ref polled for this project.
    """

    id: str
    path: str
    ref: str


class ProjectIssueCode(StrEnum):
    """
    Stable reason why one configured project needs attention.

    - ``project_not_found`` -- the source says the project does not
      exist (deleted, or renamed without a redirect). Its records are
      kept until the configuration no longer names it.
    - ``project_unavailable`` -- the project could not be read this
      time (network, timeout, server error). Its records are kept.
    - ``project_renamed`` -- the configured path now leads to a project
      with another path. The project is listed under its new path; the
      configuration should be updated.
    """

    NOT_FOUND = "project_not_found"
    UNAVAILABLE = "project_unavailable"
    RENAMED = "project_renamed"


#: Issue codes whose project is missing from the listing and whose
#: stored records must therefore be kept.
KEEP_RECORDS = frozenset(
    {ProjectIssueCode.NOT_FOUND, ProjectIssueCode.UNAVAILABLE}
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectIssue:
    """
    A problem with one configured project.

    :param code: Stable reason.
    :param project: The project path as configured.
    :param message: Actionable, secret-free description.
    """

    code: ProjectIssueCode
    project: str
    message: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ProjectListing:
    """
    The in-scope projects of a registration.

    :param projects: Projects found, without duplicates.
    :param complete: ``True`` only if no in-scope project can be
        missing, apart from the projects named by *issues* (all pages
        read, no group skipped by an error).
    :param problems: Actionable descriptions of skipped parts that make
        the listing incomplete.
    :param issues: Problems scoped to one configured project; they do
        not make the listing incomplete.
    """

    projects: tuple[SourceProject, ...]
    complete: bool = True
    problems: tuple[str, ...] = ()
    issues: tuple[ProjectIssue, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceDocument:
    """
    One ADR file found in a project listing.

    :param project: Owning project.
    :param path: POSIX file path inside the project (including the
        registration ``path`` prefix).
    :param change_token: Opaque token that changes when the content may
        have changed; ``None`` if the source offers none.
    :param changed: Whether the content may differ from the content that
        produced the stored token; polling fetches only these.
    """

    project: SourceProject
    path: str
    change_token: str | None
    changed: bool = True


@dataclass(frozen=True, slots=True, kw_only=True)
class DocumentListing:
    """
    The ADR files of one project.

    :param documents: Documents found, without duplicate paths.
    :param complete: ``True`` only if no file under the registration
        path can be missing.
    :param problems: Actionable descriptions of skipped parts.
    """

    documents: tuple[SourceDocument, ...]
    complete: bool = True
    problems: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class FetchedDocument:
    """
    The content of one document.

    :param content: The exact bytes at the source.
    :param source_url: Link (or display path) to the file at the source.
    :param author: Commit author email, if cheaply known.
    """

    content: bytes
    source_url: str | None = None
    author: str | None = None


class SourceAdapter(Protocol):
    """Reads the published ref of one source registration."""

    async def list_projects(self) -> ProjectListing:
        """
        List the in-scope projects.

        :returns: The listing.
        :raises SourceError: If no listing can be produced at all.
        """
        ...

    async def list_documents(
        self,
        project: SourceProject,
        previous_tokens: Mapping[str, str | None],
    ) -> DocumentListing:
        """
        List the ADR files of one project.

        :param project: A project from :meth:`list_projects`.
        :param previous_tokens: Stored change token per file path of
            this project (empty on the first poll).
        :returns: The listing.
        :raises SourceError: If the project cannot be listed.
        """
        ...

    async def fetch(self, document: SourceDocument) -> FetchedDocument:
        """
        Read one document.

        :param document: A document from :meth:`list_documents`.
        :returns: Its content.
        :raises SourceError: If the document cannot be read.
        """
        ...
