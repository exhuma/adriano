"""
Validation issue value types shared by the domain modules.

An issue is stored per record (and as a reason per not-indexed
document) as ``{"severity", "code", "message"}`` (see
:meth:`Issue.to_dict` / :meth:`Issue.from_dict`). Messages are short
and actionable and are meant to be shown to readers as-is.

Public API: :class:`Severity`, :class:`IssueCode`, :class:`Issue`,
:class:`Graded`, :func:`has_errors`.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Severity(StrEnum):
    """Severity of a validation issue."""

    ERROR = "error"
    WARNING = "warning"


class IssueCode(StrEnum):
    """Stable machine-readable validation issue codes."""

    BAD_YAML = "bad_yaml"
    MISSING_FRONTMATTER = "missing_frontmatter"
    MISSING_UUID = "missing_uuid"
    BAD_UUID = "bad_uuid"
    BAD_DATE = "bad_date"
    MISSING_DATE = "missing_date"
    UNKNOWN_FIELD = "unknown_field"
    BAD_FIELD_TYPE = "bad_field_type"
    #: Not-indexed reason: another file already holds the UUID.
    DUPLICATE_UUID = "duplicate_uuid"
    #: Not-indexed reason: the document could not be read at its source.
    FETCH_FAILED = "fetch_failed"
    #: Not-indexed reason (push): the document's UUID is not the pushed one.
    UUID_MISMATCH = "uuid_mismatch"
    #: Not-indexed reason (push): the push named the published ref.
    PUBLISHED_REF_NOT_ALLOWED = "published_ref_not_allowed"
    #: Not-indexed reason (push): the content exceeds the size limit.
    CONTENT_TOO_LARGE = "content_too_large"
    MISSING_TARGET = "missing_target"
    #: Read-time only: a link names a namespace that is not configured
    #: (see :mod:`app.domain.relationships`).
    UNKNOWN_NAMESPACE = "unknown_namespace"
    LEGACY_ALIAS = "legacy_alias"
    LEGACY_SIGNOFF = "legacy_signoff"
    #: Retired: no longer emitted (``corrects`` is now a legacy field).
    #: Kept so issues stored by earlier versions still decode.
    CORRECTS_ON_NON_ERRATUM = "corrects_on_non_erratum"
    ERRATUM_WITHOUT_TARGET = "erratum_without_target"
    BAD_ENCODING = "bad_encoding"
    BAD_ERRATUM_TYPE = "bad_erratum_type"
    ERRATUM_MISSING_CORRECTED_TEXT = "erratum_missing_corrected_text"
    ERRATUM_UNKNOWN_SECTION_HEADING = "erratum_unknown_section_heading"
    ERRATUM_DUPLICATE_SECTION = "erratum_duplicate_section"
    ERRATUM_TARGETS_ITSELF = "erratum_targets_itself"
    ERRATUM_RELATIONSHIP_IGNORED = "erratum_relationship_ignored"
    #: ``erratum-for`` names another namespace; the file is treated as
    #: a decision (errata stay in their namespace).
    ERRATUM_TARGET_OTHER_NAMESPACE = "erratum_target_other_namespace"
    #: Read-time only: an erratum's ``erratum-for`` resolved to another
    #: erratum (see :mod:`app.services.record_relationships`).
    ERRATUM_TARGET_IS_ERRATUM = "erratum_target_is_erratum"
    LEGACY_ERRATUM_FORMAT = "legacy_erratum_format"
    OBSOLETE_KIND_FIELD = "obsolete_kind_field"


@dataclass(frozen=True, slots=True)
class Issue:
    """
    One validation finding for a record.

    :param severity: How serious the finding is.
    :param code: Stable issue code.
    :param message: Concise, actionable human-readable message.
    """

    severity: Severity
    code: IssueCode
    message: str

    def to_dict(self) -> dict[str, str]:
        """
        Convert the issue to a JSON-serialisable mapping.

        :returns: ``{"severity": ..., "code": ..., "message": ...}``.
        """
        return {
            "severity": self.severity.value,
            "code": self.code.value,
            "message": self.message,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, str]) -> Issue:
        """
        Rebuild an issue from :meth:`to_dict` output.

        :param data: Mapping with ``severity``, ``code`` and ``message``.
        :returns: The issue.
        :raises ValueError: If severity or code is unknown.
        :raises KeyError: If a key is missing.
        """
        return cls(
            severity=Severity(data["severity"]),
            code=IssueCode(data["code"]),
            message=data["message"],
        )


def error(code: IssueCode, message: str) -> Issue:
    """
    Build an error-severity issue.

    :param code: Issue code.
    :param message: Human-readable message.
    :returns: The issue.
    """
    return Issue(Severity.ERROR, code, message)


def warning(code: IssueCode, message: str) -> Issue:
    """
    Build a warning-severity issue.

    :param code: Issue code.
    :param message: Human-readable message.
    :returns: The issue.
    """
    return Issue(Severity.WARNING, code, message)


class Graded(Protocol):
    """A finding with a severity: an :class:`Issue` or a config problem."""

    @property
    def severity(self) -> Severity:
        """The finding's severity."""
        ...


def has_errors(issues: Iterable[Graded]) -> bool:
    """
    Tell whether any finding has error severity.

    :param issues: Findings to inspect.
    :returns: ``True`` if at least one finding is an error.
    """
    return any(issue.severity is Severity.ERROR for issue in issues)
