"""
Conversions between database rows and storage-port value types.

Rows are read with Core ``select()`` over the mapped tables, so every
function here takes a :class:`~sqlalchemy.engine.RowMapping` keyed by
column name and returns a port value type.

Public API: :func:`record_values`, :func:`erratum_json`,
:func:`stored_erratum`, :func:`stored_record`, :func:`erratum_row`,
:func:`search_item`, :func:`registration`, :func:`revision`,
:func:`decision_event`, :func:`intake_run`,
:func:`not_indexed_values`, :func:`not_indexed`.
"""

import datetime
from collections.abc import Mapping
from typing import Any

from sqlalchemy.engine import RowMapping

from app.domain.approval import ApprovalStateCode, DecisionAction
from app.domain.errata import ErratumType
from app.domain.issues import Issue
from app.domain.values import Links, RecordKind, TitleSource
from app.storage.port import (
    DecisionEvent,
    ErratumRow,
    IntakeKind,
    IntakeRun,
    IntakeStatus,
    NotIndexedEntry,
    NotIndexedKey,
    NotIndexedWrite,
    PollStatus,
    RecordState,
    RecordWrite,
    Registration,
    Revision,
    SearchItem,
    StoredErratum,
    StoredRecord,
)


def record_values(record: RecordWrite, kind: RecordState) -> dict[str, Any]:
    """
    Build the ``record`` column values for an insert.

    :param record: Row content.
    :param kind: Published or candidate.
    :returns: Column name -> value, JSON columns as plain structures.
    """
    return {
        "namespace": record.namespace,
        "kind": kind.value,
        "source_id": record.source_id,
        "project": record.project,
        "path": record.path,
        "ref": record.ref,
        "adr_uuid": record.adr_uuid,
        "digest": record.digest,
        "change_token": record.change_token,
        "metadata": dict(record.metadata),
        "title": record.title,
        "title_source": record.title_source.value,
        "decision_date": record.decision_date,
        "decision_date_inferred": record.decision_date_inferred,
        "record_kind": record.record_kind.value,
        "draft": record.draft,
        "links": record.links.to_dict(),
        "rendered_html": record.rendered_html,
        "issues": [issue.to_dict() for issue in record.issues],
        "source_url": record.source_url,
        "author": record.author,
        "erratum": erratum_json(record.erratum),
    }


def erratum_json(erratum: StoredErratum | None) -> dict[str, Any] | None:
    """
    Build the ``record.erratum`` JSON value.

    :param erratum: Stored content, or ``None`` for a decision.
    :returns: The JSON object (type as its value, date as
        ``YYYY-MM-DD``), or ``None`` (SQL ``NULL``).
    """
    if erratum is None:
        return None
    date = erratum.reported_date
    return {
        "type": None if erratum.type is None else erratum.type.value,
        "section": erratum.section,
        "reported_by": erratum.reported_by,
        "reported_date": None if date is None else date.isoformat(),
        "original_html": erratum.original_html,
        "corrected_html": erratum.corrected_html,
        "notes_html": erratum.notes_html,
    }


def stored_erratum(raw: Mapping[str, Any] | None) -> StoredErratum | None:
    """
    Rebuild erratum content from ``record.erratum``.

    :param raw: Stored JSON object, or ``None``.
    :returns: The content, or ``None``.
    """
    if raw is None:
        return None
    kind = raw.get("type")
    date = raw.get("reported_date")
    return StoredErratum(
        type=None if kind is None else ErratumType(kind),
        section=raw.get("section"),
        reported_by=raw.get("reported_by"),
        reported_date=(
            None if date is None else datetime.date.fromisoformat(date)
        ),
        original_html=raw.get("original_html"),
        corrected_html=raw.get("corrected_html") or "",
        notes_html=raw.get("notes_html"),
    )


def _issues(raw: list[dict[str, str]]) -> tuple[Issue, ...]:
    """
    Rebuild stored issues.

    :param raw: Stored JSON list.
    :returns: The issues.
    """
    return tuple(Issue.from_dict(item) for item in raw)


def stored_record(row: RowMapping) -> StoredRecord:
    """
    Convert a full ``record`` row.

    :param row: Row with every ``record`` column.
    :returns: The stored record.
    """
    return StoredRecord(
        namespace=row["namespace"],
        kind=RecordState(row["kind"]),
        source_id=row["source_id"],
        project=row["project"],
        path=row["path"],
        ref=row["ref"],
        adr_uuid=row["adr_uuid"],
        digest=row["digest"],
        previous_digest=row["previous_digest"],
        change_token=row["change_token"],
        metadata=row["metadata"],
        title=row["title"],
        title_source=TitleSource(row["title_source"]),
        decision_date=row["decision_date"],
        decision_date_inferred=row["decision_date_inferred"],
        record_kind=RecordKind(row["record_kind"]),
        draft=row["draft"],
        links=Links.from_dict(row["links"]),
        rendered_html=row["rendered_html"],
        issues=_issues(row["issues"]),
        source_url=row["source_url"],
        author=row["author"],
        erratum=stored_erratum(row["erratum"]),
        first_seen_at=row["first_seen_at"],
        updated_at=row["updated_at"],
        last_seen_at=row["last_seen_at"],
    )


def erratum_row(row: RowMapping) -> ErratumRow:
    """
    Convert a reverse-lookup erratum row.

    :param row: Row with the :class:`ErratumRow` columns.
    :returns: The erratum row.
    """
    return ErratumRow(
        namespace=row["namespace"],
        kind=RecordState(row["kind"]),
        source_id=row["source_id"],
        project=row["project"],
        path=row["path"],
        ref=row["ref"],
        adr_uuid=row["adr_uuid"],
        digest=row["digest"],
        title=row["title"],
        erratum=stored_erratum(row["erratum"]),
        updated_at=row["updated_at"],
        issues=_issues(row["issues"]),
        draft=row["draft"],
    )


def search_item(row: RowMapping) -> SearchItem:
    """
    Convert a search result row.

    :param row: Row with the search columns and ``approval_state``.
    :returns: The search item.
    """
    links = Links.from_dict(row["links"])
    return SearchItem(
        namespace=row["namespace"],
        kind=RecordState(row["kind"]),
        source_id=row["source_id"],
        project=row["project"],
        path=row["path"],
        ref=row["ref"],
        adr_uuid=row["adr_uuid"],
        digest=row["digest"],
        title=row["title"],
        record_kind=RecordKind(row["record_kind"]),
        decision_date=row["decision_date"],
        decision_date_inferred=row["decision_date_inferred"],
        issues=_issues(row["issues"]),
        draft=row["draft"],
        approval_state=ApprovalStateCode(row["approval_state"]),
        corrects=links.corrects,
    )


def registration(row: RowMapping) -> Registration:
    """
    Convert a ``source_registration`` row.

    :param row: The row.
    :returns: The registration.
    """
    return Registration(
        id=row["id"],
        namespace=row["namespace"],
        type=row["type"],
        config=row["config"],
        enabled=row["enabled"],
        config_error=row["config_error"],
        last_attempt_at=row["last_attempt_at"],
        last_success_at=row["last_success_at"],
        last_status=PollStatus(row["last_status"]),
        last_error=row["last_error"],
    )


def revision(row: RowMapping) -> Revision:
    """
    Convert a ``revision`` row.

    :param row: The row.
    :returns: The snapshot.
    """
    return Revision(
        digest=row["digest"],
        content=row["content"],
        created_at=row["created_at"],
    )


def decision_event(row: RowMapping) -> DecisionEvent:
    """
    Convert a ``decision_event`` row.

    :param row: The row; its reviewer, comment and provenance columns
        are ``NULL`` when the read redacted them
        (:mod:`app.storage.postgres.events`).
    :returns: The event, ``None`` where the row was redacted.
    """
    return DecisionEvent(
        id=row["id"],
        namespace=row["namespace"],
        adr_uuid=row["adr_uuid"],
        digest=row["digest"],
        action=DecisionAction(row["action"]),
        actor_issuer=row["actor_issuer"],
        actor_subject=row["actor_subject"],
        actor_display=row["actor_display"],
        actor_email=row["actor_email"],
        comment=row["comment"],
        policy_id=row["policy_id"],
        policy_version=row["policy_version"],
        provenance=row["provenance"],
        created_at=row["created_at"],
    )


def intake_run(row: RowMapping) -> IntakeRun:
    """
    Convert an ``intake_run`` row.

    :param row: The row.
    :returns: The run.
    """
    return IntakeRun(
        id=row["id"],
        source_id=row["source_id"],
        kind=IntakeKind(row["kind"]),
        identity=row["identity"],
        delivery_id=row["delivery_id"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        status=IntakeStatus(row["status"]),
        counts=row["counts"],
        errors=row["errors"],
    )


def not_indexed_values(entry: NotIndexedWrite) -> dict[str, Any]:
    """
    Build the ``not_indexed`` column values for an insert.

    :param entry: The entry.
    :returns: Column name -> value, reasons as plain JSON.
    """
    key = entry.key
    return {
        "namespace": entry.namespace,
        "source_id": key.source_id,
        "project": key.project,
        "path": key.path,
        "ref": key.ref,
        "origin": entry.origin.value,
        "reasons": [reason.to_dict() for reason in entry.reasons],
        "digest": entry.digest,
        "holder_uuid": entry.holder_uuid,
        "change_token": entry.change_token,
        "source_url": entry.source_url,
    }


def not_indexed(row: RowMapping) -> NotIndexedEntry:
    """
    Convert a ``not_indexed`` row.

    :param row: The row.
    :returns: The entry.
    """
    return NotIndexedEntry(
        key=NotIndexedKey(
            row["source_id"], row["project"], row["path"], row["ref"]
        ),
        namespace=row["namespace"],
        origin=IntakeKind(row["origin"]),
        reasons=_issues(row["reasons"]),
        digest=row["digest"],
        holder_uuid=row["holder_uuid"],
        change_token=row["change_token"],
        source_url=row["source_url"],
        first_seen_at=row["first_seen_at"],
        last_seen_at=row["last_seen_at"],
    )
