"""
CI push intake: ``PUT`` / ``POST /api/v1/candidates``.

A pushed document goes through the same parse -> validate -> hash ->
persist path as a synced one (:mod:`app.services.ingest`), always as a
**candidate** row: a push can never write, replace or delete a
published row, and never touches approval history. The server of the
source is never asked.

The push token names the source: managers create it for one source
(:mod:`app.spaces.push_tokens`), and it opens nothing else. Checks, in
this order (each failure is answered with a stable ``code`` and a
``hint``):

1. no bearer token -> 401 ``not_authenticated``;
2. the token is not a push token -> 401 ``invalid_push_token``.
   Authentication comes first, so a stranger learns nothing about what
   the body should contain;
3. body larger than :data:`MAX_BODY_BYTES` -> 413 ``payload_too_large``;
4. malformed body (not JSON, missing/extra/invalid fields; a
   client-supplied ``digest`` is an unexpected field) -> 422
   ``invalid_request``;
5. project does not belong to the source -> 403
   ``project_out_of_scope``;
6. ``ref`` is the ref the source is read from -> 422
   ``published_ref_not_allowed``. A leading ``refs/heads/`` is ignored
   on both sides. A source without a ref is read from the default
   branch, whose name only its server knows: a push from there is
   stored as a candidate;
7. ``delivery_id`` already received for the source -> the earlier result
   (``deduplicated: true``), nothing is ingested again (checked again
   under the lock against races);
8. content larger than :data:`MAX_CONTENT_BYTES` (UTF-8) -> 413
   ``content_too_large``; content that cannot be encoded as UTF-8
   (lone surrogates) -> 422 ``bad_encoding``;
9. document without usable frontmatter or UUID -> 422
   ``invalid_document`` with the ``issues`` list; document UUID other
   than ``adr_uuid`` -> 422 ``uuid_mismatch``;
10. the UUID is held in the space by a published ADR, or by a candidate
    of the same ref, of another source or project -> 409
    ``duplicate_uuid`` (the holder rule of
    :mod:`app.services.intake_queue`);
11. ``POST`` and the candidate ``(space, adr_uuid, ref)`` exists -> 409
    ``candidate_exists``. Candidates are keyed by space, UUID and ref
    alone, so a ``PUT`` for that UUID and ref replaces the same
    candidate.

Checks 10 and 11 run under the lock of the space, after the token has
been checked again: its source may have been removed meanwhile. Refused
pushes that concern a document (checks 6, 8, 9 and 10) are written to the
not-indexed list with origin ``push``; a later successful push for the
same location clears that entry (see :mod:`app.services.intake_queue`). A
refused delivery can be retried with the same ``delivery_id``.
"""

import logging
import uuid
from dataclasses import dataclass
from enum import StrEnum

from purveyor.tokens import hash_token

from app.domain.issues import Issue
from app.errors import (
    AdrianoError,
    CandidateExistsError,
    ConflictError,
    PayloadTooLargeError,
)
from app.services.ingest import (
    PreparedDocument,
    ingest_document,
    prepare_document,
)
from app.services.intake_checks import (
    MAX_BODY_BYTES,
    MAX_CONTENT_BYTES,
    CandidateSubmission,
    auth_error,
    build_document,
    check_document,
    check_target,
    decode_body,
    issues_json,
    validate_submission,
)
from app.services.intake_queue import (
    clear_push_entry,
    ensure_not_held_elsewhere,
    queue_rejection,
)
from app.storage.port import (
    CatalogStore,
    CatalogStoreProvider,
    JsonObject,
    PushTarget,
    RecordState,
)

__all__ = [
    "MAX_BODY_BYTES",
    "MAX_CONTENT_BYTES",
    "CandidateSubmission",
    "IntakeMode",
    "IntakeResult",
    "submit_candidate",
]

logger = logging.getLogger(__name__)


class IntakeMode(StrEnum):
    """``PUT`` (create or replace) or ``POST`` (create only)."""

    REPLACE = "put"
    CREATE = "post"


@dataclass(frozen=True, slots=True, kw_only=True)
class IntakeResult:
    """
    Outcome of one candidate submission.

    :param space: Space of the source, and so of the ADR.
    :param adr_uuid: UUID of the candidate's ADR.
    :param ref: Ref of the candidate (with the UUID, its key).
    :param digest: Server-computed canonical digest.
    :param created: A new candidate row was inserted.
    :param updated: An existing candidate got new content.
    :param deduplicated: The delivery id was seen before; nothing was
        ingested and this is the earlier result.
    :param issues: Per-document validation issues (non-blocking).
    """

    space: str
    adr_uuid: uuid.UUID
    ref: str
    digest: str
    created: bool
    updated: bool
    deduplicated: bool
    issues: tuple[Issue, ...]


def _to_json(result: IntakeResult) -> JsonObject:
    """Serialise a result, to answer a repeated delivery with it."""
    return {
        "adr_uuid": str(result.adr_uuid),
        "ref": result.ref,
        "digest": result.digest,
        "created": result.created,
        "updated": result.updated,
        "issues": issues_json(result.issues),
    }


def _earlier(
    store: CatalogStore, target: PushTarget, delivery_id: str | None
) -> IntakeResult | None:
    """Find the earlier result of a delivery id, if any."""
    if delivery_id is None:
        return None
    stored = store.find_delivery(target.id, delivery_id)
    if stored is None:
        return None
    issues = stored["issues"]
    return IntakeResult(
        space=target.space,
        adr_uuid=uuid.UUID(str(stored["adr_uuid"])),
        ref=str(stored["ref"]),
        digest=str(stored["digest"]),
        created=bool(stored["created"]),
        updated=bool(stored["updated"]),
        deduplicated=True,
        issues=tuple(
            Issue.from_dict(item)  # pyright: ignore[reportArgumentType]
            for item in (issues if isinstance(issues, list) else [])
        ),
    )


def _authenticate(store: CatalogStore, token: str) -> PushTarget:
    """
    Find the source of a push token.

    :param store: Store of the caller's unit of work, during which the
        source cannot be removed.
    :param token: The token.
    :returns: The source.
    :raises app.errors.AuthenticationError: ``invalid_push_token``.
    """
    target = store.find_push_target(hash_token(token))
    if target is None:
        raise auth_error("push token not accepted", presented=True)
    return target


def _ingest(
    provider: CatalogStoreProvider,
    token: str,
    target: PushTarget,
    prepared: PreparedDocument,
    submission: CandidateSubmission,
    mode: IntakeMode,
) -> IntakeResult:
    """
    Store the candidate under the lock of the space.

    :param provider: Storage provider.
    :param token: The push token.
    :param target: The source of the token.
    :param prepared: Parsed, checked document.
    :param submission: The validated body.
    :param mode: ``PUT`` or ``POST`` semantics.
    :returns: The outcome.
    :raises app.errors.ConflictError: ``duplicate_uuid`` or
        ``candidate_exists``.
    :raises app.errors.AuthenticationError: If the source is gone.
    """
    with provider.unit_of_work() as store:
        store.lock_space(target.space)
        _authenticate(store, token)
        earlier = _earlier(store, target, submission.delivery_id)
        if earlier is not None:
            return earlier
        ensure_not_held_elsewhere(store, target, submission)
        try:
            outcome = ingest_document(
                store,
                prepared,
                RecordState.CANDIDATE,
                create_only=mode is IntakeMode.CREATE,
            )
        except CandidateExistsError as exc:
            raise ConflictError(
                "a candidate for this ADR and ref exists",
                code="candidate_exists",
                hint="use PUT to replace an existing candidate",
            ) from exc
        result = IntakeResult(
            space=target.space,
            adr_uuid=outcome.adr_uuid,
            ref=outcome.ref,
            digest=outcome.digest,
            created=outcome.created,
            updated=outcome.digest_changed,
            deduplicated=False,
            issues=outcome.issues,
        )
        clear_push_entry(store, target, submission)
        if submission.delivery_id is not None:
            store.put_delivery(
                target.id, submission.delivery_id, _to_json(result)
            )
    return result


def _submit(
    provider: CatalogStoreProvider,
    token: str,
    target: PushTarget,
    submission: CandidateSubmission,
    mode: IntakeMode,
) -> IntakeResult:
    """Run checks 5 to 11 of the module docstring, then ingest."""
    check_target(target, submission)
    with provider.unit_of_work() as store:
        earlier = _earlier(store, target, submission.delivery_id)
    if earlier is not None:
        return earlier
    prepared = prepare_document(build_document(target, submission))
    check_document(prepared, submission)
    return _ingest(provider, token, target, prepared, submission, mode)


def _queue_refusal(
    provider: CatalogStoreProvider,
    target: PushTarget,
    submission: CandidateSubmission,
    refusal: AdrianoError,
) -> None:
    """
    List a refused document as not indexed (never raises).

    :param provider: Storage provider.
    :param target: The source of the token.
    :param submission: The validated body.
    :param refusal: The refusal.
    """
    try:
        with provider.unit_of_work() as store:
            store.lock_space(target.space)
            queue_rejection(store, target, submission, refusal)
    except Exception:  # the refusal itself must still reach the caller
        logger.exception("could not queue a refused push as not indexed")


def submit_candidate(
    provider: CatalogStoreProvider,
    *,
    token: str | None,
    body: bytes,
    mode: IntakeMode,
) -> IntakeResult:
    """
    Authenticate, validate and ingest one pushed candidate.

    Blocking (synchronous database calls): call it from a worker thread.

    :param provider: Storage provider.
    :param token: Bearer token of the request, if any.
    :param body: Raw request body (read with a cap slightly above
        :data:`MAX_BODY_BYTES`).
    :param mode: ``PUT`` or ``POST`` semantics.
    :returns: The outcome.
    :raises app.errors.AdrianoError: The refusals listed in the module
        docstring.
    """
    if not token:
        raise auth_error("a push token is required", presented=False)
    with provider.unit_of_work() as store:
        target = _authenticate(store, token)
    if len(body) > MAX_BODY_BYTES:
        raise PayloadTooLargeError(
            f"the request body exceeds {MAX_BODY_BYTES} bytes",
            code="payload_too_large",
            hint="ADR files must be at most 1 MiB",
        )
    submission = validate_submission(decode_body(body))
    try:
        return _submit(provider, token, target, submission, mode)
    except AdrianoError as refusal:
        _queue_refusal(provider, target, submission, refusal)
        raise
