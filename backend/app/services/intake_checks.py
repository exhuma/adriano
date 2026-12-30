"""
Request validation and refusal checks of CI push intake.

Pure helpers used by :mod:`app.services.intake` (which owns the
order of the checks and the write); see that module's
docstring for the full contract. Nothing here touches storage.
"""

import json
import uuid
from collections.abc import Sequence
from pathlib import PurePosixPath
from typing import Annotated

from purveyor.sources.settings import GitLabSettings
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)

from app.domain.frontmatter import JsonValue
from app.domain.issues import Issue, IssueCode
from app.domain.nul import WithoutNul
from app.errors import (
    AuthenticationError,
    ForbiddenError,
    PayloadTooLargeError,
    ValidationFailedError,
)
from app.services.ingest import IncomingDocument, PreparedDocument
from app.storage.port import PushTarget

__all__ = [
    "MAX_BODY_BYTES",
    "MAX_CONTENT_BYTES",
    "CandidateSubmission",
    "auth_error",
    "build_document",
    "check_document",
    "check_target",
    "decode_body",
    "document_path",
    "issues_json",
    "published_ref",
    "validate_submission",
]

#: Largest accepted Markdown document (UTF-8 bytes).
MAX_CONTENT_BYTES = 1024 * 1024
#: Largest accepted request body (JSON escaping may inflate content).
MAX_BODY_BYTES = 8 * 1024 * 1024

#: Issue codes that make a pushed document unusable as a candidate.
_BLOCKING = frozenset(
    {
        IssueCode.MISSING_FRONTMATTER,
        IssueCode.BAD_YAML,
        IssueCode.MISSING_UUID,
        IssueCode.BAD_UUID,
        IssueCode.BAD_ENCODING,
    }
)

#: Plain alias (not ``type``) so the JSON schema inlines it.
_Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=255),
    WithoutNul,
]


class CandidateSubmission(BaseModel):
    """Body of ``PUT``/``POST /api/v1/candidates``; extra keys -> 422."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    project: _Text = Field(description="Owning project path.")
    adr_uuid: uuid.UUID = Field(description="UUID of the pushed ADR.")
    ref: _Text = Field(description="Branch/ref the content comes from.")
    content: Annotated[str, WithoutNul] = Field(
        description="The complete Markdown file."
    )
    path: Annotated[str, WithoutNul] | None = Field(
        default=None,
        max_length=512,
        description=(
            "File path inside the project (for title/date fallbacks and "
            "provenance); default `<adr_uuid>.md` in the folder of the source."
        ),
    )
    delivery_id: _Text | None = Field(
        default=None, description="CI event/delivery id for retry dedup."
    )
    author: (
        Annotated[str, StringConstraints(max_length=320), WithoutNul] | None
    ) = Field(default=None, description="Author email (self-approval check).")

    @field_validator("path")
    @classmethod
    def _relative_markdown(cls, value: str | None) -> str | None:
        """
        Require a project-relative ``.md`` path without ``..``.

        :param value: Submitted path.
        :returns: The path without surrounding slashes or whitespace.
        :raises ValueError: If the path is unusable.
        """
        if value is None:
            return None
        stripped = value.strip().strip("/")
        parts = PurePosixPath(stripped).parts
        if not stripped or ".." in parts or not stripped.endswith(".md"):
            raise ValueError("must be a relative `.md` path without `..`")
        return stripped


def auth_error(message: str, *, presented: bool) -> AuthenticationError:
    """
    Build the 401 for a missing or unacceptable push token.

    :param message: Reason (never contains the token).
    :param presented: Whether the request carried a token.
    :returns: The error.
    """
    return AuthenticationError(
        message,
        code="invalid_push_token" if presented else "not_authenticated",
        token_presented=presented,
        hint=(
            "send `Authorization: Bearer <push token>` with a push token of "
            "the source"
        ),
    )


def decode_body(body: bytes) -> object:
    """
    Decode a JSON body.

    :param body: Raw request body.
    :returns: The decoded value; ``None`` when it is not valid JSON.
    """
    try:
        return json.loads(body)
    except ValueError:
        return None


def validate_submission(raw: object) -> CandidateSubmission:
    """
    Validate the decoded body.

    :param raw: Decoded JSON (``None`` when the body was not JSON).
    :returns: The submission.
    :raises ValidationFailedError: ``invalid_request`` with ``errors``.
    """
    hint = "send the JSON body documented in the OpenAPI schema"
    if raw is None:
        raise ValidationFailedError(
            "the body is not valid JSON", code="invalid_request", hint=hint
        )
    try:
        return CandidateSubmission.model_validate(raw)
    except ValidationError as exc:
        errors: list[JsonValue] = [
            {
                "loc": [str(part) for part in error["loc"]],
                "message": error["msg"],
                "type": error["type"],
            }
            for error in exc.errors(include_url=False, include_input=False)
        ]
        raise ValidationFailedError(
            "the request body is invalid",
            code="invalid_request",
            hint=hint + "; unexpected fields (e.g. `digest`) are refused",
            extra={"errors": errors},
        ) from exc


def _branch(ref: str) -> str:
    """Strip a leading ``refs/heads/`` for ref comparisons."""
    return ref.removeprefix("refs/heads/")


def _in_scope(target: PushTarget, project: str) -> bool:
    """
    Tell whether a source reads a project, without asking its server.

    :param target: The source of the token.
    :param project: The project path of the push.
    :returns: For GitLab, whether the project or a group above it is
        configured; otherwise whether the last sync found it.
    """
    if target.adapter != "gitlab":
        return project in target.projects
    source = GitLabSettings.model_validate(target.settings)
    path = project.casefold()
    return path in map(str.casefold, source.projects) or any(
        path.startswith(f"{group}/".casefold()) for group in source.groups
    )


def published_ref(target: PushTarget) -> str | None:
    """
    Read the branch or tag a source is read from.

    :param target: The source of the token.
    :returns: The ref; ``None`` for the default branch, whose name only
        the server of the source knows, and for a folder.
    """
    ref = target.settings.get("ref")
    return ref if isinstance(ref, str) else None


def check_target(target: PushTarget, submission: CandidateSubmission) -> None:
    """
    Check the project and the ref against the source.

    :param target: The source of the token.
    :param submission: The validated body.
    :raises ForbiddenError: ``project_out_of_scope``.
    :raises ValidationFailedError: ``published_ref_not_allowed``.
    """
    if not _in_scope(target, submission.project):
        raise ForbiddenError(
            f"project {submission.project!r} does not belong to the source "
            f"{target.name!r}",
            code="project_out_of_scope",
            hint="use a token of the source that reads this project; a new "
            "source knows its project after the first sync",
        )
    published = published_ref(target)
    if published and _branch(submission.ref) == _branch(published):
        raise ValidationFailedError(
            f"ref {submission.ref!r} is the published ref of {target.name!r}",
            code="published_ref_not_allowed",
            hint=(
                "published content is read from the source; push candidates "
                "from feature branches only"
            ),
        )


def document_path(target: PushTarget, submission: CandidateSubmission) -> str:
    """
    Name the file path of a pushed document.

    :param target: The source of the token.
    :param submission: The validated body.
    :returns: The submitted path, else ``<adr_uuid>.md`` in the folder
        the source reads.
    """
    folder = target.settings.get("path") or ""
    return submission.path or f"{folder}/{submission.adr_uuid}.md".strip("/")


def build_document(
    target: PushTarget, submission: CandidateSubmission
) -> IncomingDocument:
    """
    Build the ingest input from a submission.

    The document belongs to the space of the source.

    :param target: The source of the token.
    :param submission: The validated body.
    :returns: The document.
    :raises PayloadTooLargeError: ``content_too_large``.
    :raises ValidationFailedError: ``bad_encoding``.
    """
    try:
        content = submission.content.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValidationFailedError(
            "the content cannot be encoded as UTF-8",
            code="bad_encoding",
            hint="send the file as valid UTF-8 text",
        ) from exc
    if len(content) > MAX_CONTENT_BYTES:
        raise PayloadTooLargeError(
            f"the content exceeds {MAX_CONTENT_BYTES} bytes",
            code="content_too_large",
            hint="ADR files must be at most 1 MiB",
        )
    return IncomingDocument(
        source_id=target.id,
        space=target.space,
        project=submission.project,
        path=document_path(target, submission),
        ref=submission.ref,
        read=lambda: content,
        author=submission.author,
    )


def check_document(
    prepared: PreparedDocument, submission: CandidateSubmission
) -> None:
    """
    Refuse unusable documents and UUID mismatches.

    :param prepared: Parsed document.
    :param submission: The validated body.
    :raises ValidationFailedError: ``invalid_document`` (with
        ``issues``) or ``uuid_mismatch``.
    """
    issues = prepared.parsed.issues
    if any(issue.code in _BLOCKING for issue in issues):
        raise ValidationFailedError(
            "the document cannot be indexed",
            code="invalid_document",
            hint="fix the listed issues in the file's YAML frontmatter",
            extra={"issues": issues_json(issues)},
        )
    if prepared.parsed.adr_uuid != submission.adr_uuid:
        raise ValidationFailedError(
            f"the document uuid {prepared.parsed.adr_uuid} does not match "
            f"adr_uuid {submission.adr_uuid}",
            code="uuid_mismatch",
            hint="send the `uuid` from the file's frontmatter as adr_uuid",
        )


def issues_json(issues: Sequence[Issue]) -> list[JsonValue]:
    """
    Serialise issues to JSON values.

    :param issues: Validation issues.
    :returns: One ``{severity, code, message}`` object per issue.
    """
    return [dict(issue.to_dict()) for issue in issues]
