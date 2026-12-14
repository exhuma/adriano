"""
Unified diff between stored snapshots.

Served at ``GET /api/v1/ns/{namespace}/records/{adr_uuid}/diff``.

The diff compares the exact canonical snapshots in the ``revision``
store (never Git history). Defaults:

- ``from``: the ADR's last decided snapshot other than the
  current digest (latest acceptance, else latest rejection,
  :func:`app.domain.approval.last_decided`); else the record's
  ``previous_digest``; else there is no base (``reason:
  "no_prior_revision"``).
- ``to``: the record's current digest.

Only digests related to the record may be requested: its current and
previous digest, digests decided for its ADR (namespace and UUID),
and the current digests of the other rows of its ADR. Any other digest
is answered with 404 ``unknown_revision``, so the endpoint cannot be
used to read arbitrary snapshots. Comparing needs ``read`` on the
namespace (ADR 0028), so the record, its rows and its decisions are
read with the caller's compare visibility
(:attr:`~app.auth.access.CallerAccess.compare_visibility`), which is
full only. A record the caller sees only at the published level is
hidden here like any other and answers 404 ``record_not_found`` like
an unknown one, and no decision read here is ever redacted. The route
refuses that level before this runs, with 401 or 403
(:func:`~app.auth.deps.require_comparable`).

Public API: :class:`DiffEndpoint`, :class:`RecordDiff`,
:func:`diff_record`, :func:`short_digest`.
"""

import datetime
import difflib
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.approval import DecisionAction, last_decided
from app.domain.visibility import Visibility
from app.errors import NotFoundError
from app.services.record_lookup import RecordAddress, require_record
from app.storage.port import CatalogStore, DecisionEvent, StoredRecord

__all__ = ["DiffEndpoint", "RecordDiff", "diff_record", "short_digest"]

_SHORT_HEX = 12


@dataclass(frozen=True, slots=True, kw_only=True)
class DiffEndpoint:
    """
    One side of a diff.

    :param digest: Digest of the snapshot.
    :param label: What the snapshot is, e.g. ``last accepted``,
        ``last rejected``, ``previous revision``, ``current revision``.
    :param decided_at: When it was decided, for decided snapshots.
    """

    digest: str
    label: str
    decided_at: datetime.datetime | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordDiff:
    """
    A unified diff between two snapshots of one ADR.

    :param namespace: Namespace of the ADR.
    :param adr_uuid: UUID of the ADR.
    :param base: The ``from`` side, ``None`` without a prior revision.
    :param target: The ``to`` side.
    :param reason: ``no_prior_revision`` when there is no base.
    :param unified_diff: ``difflib`` unified diff text (empty when the
        snapshots are identical or there is no base).
    :param identical: Whether both snapshots are the same content.
    :param lines_added: Number of added lines.
    :param lines_removed: Number of removed lines.
    """

    namespace: str
    adr_uuid: uuid.UUID
    base: DiffEndpoint | None
    target: DiffEndpoint
    reason: str | None
    unified_diff: str
    identical: bool
    lines_added: int
    lines_removed: int


def short_digest(digest: str) -> str:
    """
    Shorten a digest for display (algorithm prefix kept).

    :param digest: Full digest string.
    :returns: ``<algorithm>:<first 12 hex>``.
    """
    algorithm, _, hexdigest = digest.partition(":")
    return f"{algorithm}:{hexdigest[:_SHORT_HEX]}"


def _latest_event(
    events: Sequence[DecisionEvent], digest: str
) -> DecisionEvent | None:
    """Latest decision for *digest*, if any."""
    matching = [e for e in events if e.digest == digest]
    return max(matching, key=lambda e: (e.created_at, e.id), default=None)


def _endpoint(
    record: StoredRecord,
    events: Sequence[DecisionEvent],
    digest: str,
) -> DiffEndpoint:
    """
    Label a digest relative to the record.

    :param record: The viewed record.
    :param events: Every decision event of its ADR.
    :param digest: The digest to label.
    :returns: The labelled endpoint.
    """
    if digest == record.digest:
        return DiffEndpoint(digest=digest, label="current revision")
    event = _latest_event(events, digest)
    if event is not None:
        default = last_decided(
            [e.as_view() for e in events], exclude_digest=record.digest
        )
        accepted = event.action is DecisionAction.ACCEPTED
        word = "accepted" if accepted else "rejected"
        prefix = "last " if default and default.digest == digest else ""
        return DiffEndpoint(
            digest=digest, label=f"{prefix}{word}", decided_at=event.created_at
        )
    if digest == record.previous_digest:
        return DiffEndpoint(digest=digest, label="previous revision")
    return DiffEndpoint(digest=digest, label="other revision")


def _default_base(
    record: StoredRecord, events: Sequence[DecisionEvent]
) -> str | None:
    """Pick the default ``from`` digest (module docstring)."""
    decided = last_decided(
        [e.as_view() for e in events], exclude_digest=record.digest
    )
    if decided is not None:
        return decided.digest
    return record.previous_digest


def _allowed(
    record: StoredRecord,
    events: Sequence[DecisionEvent],
    siblings: Sequence[StoredRecord],
) -> set[str]:
    """Digests this record's diff may reference."""
    allowed = {record.digest, *(e.digest for e in events)}
    allowed |= {s.digest for s in siblings}
    if record.previous_digest:
        allowed.add(record.previous_digest)
    return allowed


def _content(store: CatalogStore, digest: str) -> str:
    """Read a snapshot or answer 404."""
    revision = store.get_revision(digest)
    if revision is None:
        raise NotFoundError(
            f"snapshot {short_digest(digest)} is not stored",
            code="unknown_revision",
        )
    return revision.content


def _unified(
    base: DiffEndpoint, target: DiffEndpoint, old: str, new: str
) -> tuple[str, int, int]:
    """
    Compute the unified diff text and line counts.

    :param base: The ``from`` side.
    :param target: The ``to`` side.
    :param old: Base snapshot text.
    :param new: Target snapshot text.
    :returns: ``(text, added, removed)``.
    """
    lines = list(
        difflib.unified_diff(
            old.splitlines(),
            new.splitlines(),
            fromfile=f"{short_digest(base.digest)} ({base.label})",
            tofile=f"{short_digest(target.digest)} ({target.label})",
            lineterm="",
        )
    )
    body = lines[2:]
    added = sum(1 for line in body if line.startswith("+"))
    removed = sum(1 for line in body if line.startswith("-"))
    text = "\n".join(lines) + "\n" if lines else ""
    return text, added, removed


def _require_related(allowed: set[str], *digests: str | None) -> None:
    """
    Refuse requested digests unrelated to the record.

    :param allowed: Digests the record's diff may reference.
    :param digests: Requested digests (``None`` = default).
    :raises NotFoundError: ``unknown_revision``.
    """
    for digest in digests:
        if digest is not None and digest not in allowed:
            raise NotFoundError(
                "this revision is not related to the record",
                code="unknown_revision",
                hint="use a digest from the record's history",
            )


def _diff(
    record: StoredRecord,
    base: DiffEndpoint | None,
    target: DiffEndpoint,
    old: str | None,
    new: str,
) -> RecordDiff:
    """
    Build the diff of the record's two snapshots.

    :param record: The viewed record.
    :param base: The ``from`` side, ``None`` without a prior revision.
    :param target: The ``to`` side.
    :param old: Base snapshot text, ``None`` without a base.
    :param new: Target snapshot text.
    :returns: The diff.
    """
    if base is None or old is None:
        return RecordDiff(
            namespace=record.namespace,
            adr_uuid=record.adr_uuid,
            base=None,
            target=target,
            reason="no_prior_revision",
            unified_diff="",
            identical=False,
            lines_added=0,
            lines_removed=0,
        )
    text, added, removed = _unified(base, target, old, new)
    return RecordDiff(
        namespace=record.namespace,
        adr_uuid=record.adr_uuid,
        base=base,
        target=target,
        reason=None,
        unified_diff=text,
        identical=old == new,
        lines_added=added,
        lines_removed=removed,
    )


def diff_record(
    store: CatalogStore,
    address: RecordAddress,
    *,
    from_digest: str | None = None,
    to_digest: str | None = None,
    visibility: Visibility,
) -> RecordDiff:
    """
    Diff two snapshots of an ADR.

    Snapshots are read by digest, but only digests of rows and
    decisions the caller can see are accepted.

    :param store: Store of the caller's unit of work.
    :param address: The record row: ADR (namespace and UUID) and
        optional candidate ref.
    :param from_digest: Base digest; default per the module docstring.
    :param to_digest: Target digest; default the current digest.
    :param visibility: What the caller may compare: full visibility
        only (:attr:`~app.auth.access.CallerAccess.compare_visibility`).
    :returns: The diff.
    :raises NotFoundError: ``record_not_found`` (also for an unknown
        namespace or a record the caller may not see) or
        ``unknown_revision``.
    """
    record = require_record(store, address, visibility=visibility)
    events = store.list_decisions(record.id, visibility=visibility)
    siblings = store.list_records(record.id, visibility=visibility)
    _require_related(_allowed(record, events, siblings), from_digest, to_digest)
    target = _endpoint(record, events, to_digest or record.digest)
    base_digest = from_digest or _default_base(record, events)
    new = _content(store, target.digest)
    if base_digest is None:
        return _diff(record, None, target, None, new)
    base = _endpoint(record, events, base_digest)
    return _diff(record, base, target, _content(store, base.digest), new)
