"""
Formal accept/reject decisions.

Served at ``POST /api/v1/spaces/{space}/records/{adr_uuid}/decisions``.
A decision binds to the ADR (space and UUID) and the digest of the
addressed row's **current** content at request time (the row is the published
one, or a candidate picked by its ref; see
:func:`app.services.record_lookup.require_record`); the server sets the
event id and timestamp. The ADR is decided under the approval policy
of its space. Checks, in this order (the same rules give
the detail page's ``can_decide`` through :func:`decision_blocker`):

1. the record exists and the caller can read its space
   (:attr:`~app.auth.access.CallerAccess.read_visibility`; deciding
   needs read) -> else 404 ``record_not_found`` (an unknown space
   answers the same);
2. the content is not a draft (``draft: true``, or an invalid
   ``draft`` value) -> else 409 ``draft``;
3. the space requires approval -> else 409 ``approval_not_required``;
4. the caller has the permission to review in the space -> else 403
   ``not_eligible``;
5. the content is approvable (valid UTF-8) -> else 409
   ``not_approvable``;
6. not a self-approval (when the policy disallows it) -> else 403
   ``self_approval``. Self-approval means the reviewer's verified
   email equals the record ``author`` (case-insensitive). Records
   without an author (such as files from a folder) cannot be detected;
7. ``expected_digest``, when sent, equals the current digest -> else
   409 ``digest_changed`` (the reviewer never decides content they did
   not see);
8. no decision exists for (space, UUID, digest) -> else 409
   ``already_decided`` (also on a concurrent race, through the unique
   constraint).

Events are append-only (database trigger); nothing here updates or
deletes one. Their ``provenance`` is a historical snapshot of the
decided row (kind, source, project, ref, path, source URL), not a
reference to it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.auth.access import ReviewerEligibility
from app.domain.approval import (
    DecisionAction,
    Policy,
    is_self_approval,
)
from app.domain.issues import Issue, IssueCode
from app.domain.visibility import Visibility
from app.errors import (
    AdrianoError,
    ConflictError,
    DecisionExistsError,
    ForbiddenError,
)
from app.services.record_lookup import RecordAddress, require_record
from app.storage.port import (
    CatalogStoreProvider,
    DecisionEvent,
    NewDecision,
    StoredRecord,
)

__all__ = [
    "Approvable",
    "DecisionBlocker",
    "DecisionRequest",
    "Reviewer",
    "approval_blocker",
    "decision_blocker",
    "record_decision",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Reviewer:
    """
    The caller of a decision.

    :param id: Adriano's own id of the user.
    :param display: Display name.
    :param email: Verified email, if known.
    :param eligibility: Whether they may review in the space.
    """

    id: str
    display: str | None
    email: str | None
    eligibility: ReviewerEligibility


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionRequest:
    """
    What a reviewer asks to decide.

    :param address: The record row: ADR and optional candidate ref.
    :param action: Accepted or rejected.
    :param comment: Optional reviewer comment (blank means none).
    :param expected_digest: Digest the reviewer saw, if sent.
    """

    address: RecordAddress
    action: DecisionAction
    comment: str | None = None
    expected_digest: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DecisionBlocker:
    """
    Why the caller cannot decide a record now.

    :param code: Stable machine-readable code.
    :param message: Reader-facing reason.
    :param hint: What can be done about it.
    :param forbidden: ``True`` for caller-specific refusals (HTTP 403),
        ``False`` for state conflicts (HTTP 409).
    """

    code: str
    message: str
    hint: str
    forbidden: bool = False

    def to_error(self) -> AdrianoError:
        """
        Convert to the domain error raised by the decision endpoint.

        :returns: A :class:`ForbiddenError` or :class:`ConflictError`.
        """
        error_type = ForbiddenError if self.forbidden else ConflictError
        return error_type(self.message, code=self.code, hint=self.hint)


class Approvable(Protocol):
    """The fields of a stored row that decide whether it is approvable."""

    @property
    def issues(self) -> tuple[Issue, ...]:
        """Stored validation issues."""
        ...


def approval_blocker(record: Approvable) -> str | None:
    """
    Explain why a stored row's content cannot be decided at all.

    A stored row always has a valid UUID, so only the encoding blocks.

    :param record: The row.
    :returns: A reader-facing reason, or ``None`` if approvable.
    """
    if any(i.code is IssueCode.BAD_ENCODING for i in record.issues):
        return "the file is not valid UTF-8"
    return None


_DRAFT_BLOCKER = DecisionBlocker(
    code="draft",
    message="this content is a draft; a draft cannot be accepted or rejected",
    hint="the author removes `draft: true` from the header when the "
    "content is ready for review; the change is picked up on the next "
    "sync or push",
)


def _policy_blocker(
    policy: Policy, reviewer: Reviewer
) -> DecisionBlocker | None:
    """Apply checks 3 and 4 of the module docstring."""
    if not policy.required:
        return DecisionBlocker(
            code="approval_not_required",
            message="this space does not require approval",
            hint="no decision is needed",
        )
    if not reviewer.eligibility.eligible:
        return DecisionBlocker(
            code="not_eligible",
            message=reviewer.eligibility.reason,
            hint="ask a manager of the space for the permission to review",
            forbidden=True,
        )
    return None


def _content_blocker(
    policy: Policy,
    record: StoredRecord,
    events: Sequence[DecisionEvent],
    reviewer: Reviewer,
    expected_digest: str | None,
) -> DecisionBlocker | None:
    """Apply checks 5-8 of the module docstring."""
    reason = approval_blocker(record)
    if reason is not None:
        return DecisionBlocker(
            code="not_approvable",
            message=f"this content cannot be decided: {reason}",
            hint="fix the file at its source; it is re-indexed on the next "
            "sync or push",
        )
    if is_self_approval(policy, reviewer.email, record.author):
        return DecisionBlocker(
            code="self_approval",
            message="you are the author of this content and the policy "
            "disallows self-approval",
            hint="ask another eligible reviewer to decide",
            forbidden=True,
        )
    if expected_digest is not None and expected_digest != record.digest:
        return DecisionBlocker(
            code="digest_changed",
            message="the content changed since you loaded it",
            hint="reload the record, review the new content, then decide",
        )
    if any(event.digest == record.digest for event in events):
        return DecisionBlocker(
            code="already_decided",
            message="a decision for this exact content already exists",
            hint="decisions are final per content hash; changed content "
            "gets its own decision",
        )
    return None


def decision_blocker(
    record: StoredRecord,
    events: Sequence[DecisionEvent],
    policy: Policy,
    reviewer: Reviewer,
    *,
    expected_digest: str | None = None,
) -> DecisionBlocker | None:
    """
    Tell why *reviewer* cannot decide *record* now, if they cannot.

    :param record: The record row.
    :param events: Every decision event of the record's ADR.
    :param policy: The approval policy of the record's space.
    :param reviewer: The caller.
    :param expected_digest: Digest the caller saw, if sent.
    :returns: The first failing check (module docstring), or ``None``.
    """
    if record.draft:
        return _DRAFT_BLOCKER
    return _policy_blocker(policy, reviewer) or _content_blocker(
        policy, record, events, reviewer, expected_digest
    )


def _provenance(record: StoredRecord) -> dict[str, str | None]:
    """Snapshot the decided row at decision time (historical data)."""
    return {
        "kind": record.kind.value,
        "source": record.source,
        "project": record.project,
        "ref": record.ref,
        "path": record.path,
        "source_url": record.source_url,
    }


def _new_decision(
    record: StoredRecord,
    action: DecisionAction,
    comment: str | None,
    reviewer: Reviewer,
) -> NewDecision:
    """
    Describe the decision on a record's current content.

    :param record: The decided row.
    :param action: Accepted or rejected.
    :param comment: Optional reviewer comment (blank means none).
    :param reviewer: The caller.
    :returns: The event to append.
    """
    return NewDecision(
        space=record.space,
        adr_uuid=record.adr_uuid,
        digest=record.digest,
        action=action,
        actor_id=reviewer.id,
        actor_display=reviewer.display,
        actor_email=reviewer.email,
        comment=(comment or "").strip() or None,
        provenance=_provenance(record),
    )


def record_decision(
    provider: CatalogStoreProvider,
    request: DecisionRequest,
    *,
    reviewer: Reviewer,
    policy: Policy,
    visibility: Visibility,
) -> DecisionEvent:
    """
    Append an accept/reject decision for a record's current content.

    :param provider: Storage provider.
    :param request: The record row, action, comment and expected digest.
    :param reviewer: The caller.
    :param policy: The approval policy of the addressed space (which is
        the record's).
    :param visibility: Where the caller may decide: a user's is
        :attr:`~app.auth.access.CallerAccess.read_visibility` (full
        visibility of the spaces they read; deciding needs read).
        Being full only, it never reads a redacted decision event.
    :returns: The stored event.
    :raises app.errors.NotFoundError: ``record_not_found`` (see
        :func:`~app.services.record_lookup.require_record`), also when
        the space is deleted meanwhile.
    :raises ForbiddenError: ``not_eligible`` / ``self_approval``.
    :raises ConflictError: ``draft``,
        ``approval_not_required``, ``not_approvable``,
        ``digest_changed``, ``already_decided``.
    """
    with provider.unit_of_work() as store:
        record = require_record(store, request.address, visibility=visibility)
        events = store.list_decisions(record.id, visibility=visibility)
        blocker = decision_blocker(
            record,
            events,
            policy,
            reviewer,
            expected_digest=request.expected_digest,
        )
        if blocker is not None:
            raise blocker.to_error()
        decision = _new_decision(
            record, request.action, request.comment, reviewer
        )
        try:
            return store.append_decision(decision)
        except DecisionExistsError as exc:
            raise ConflictError(
                "a decision for this exact content already exists",
                code="already_decided",
                hint="reload the record to see the recorded decision",
            ) from exc
