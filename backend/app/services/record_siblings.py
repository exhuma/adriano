"""
The other rows of a record's ADR, for the record detail page.

An ADR has at most one published row and any number of candidates, all
in one namespace. The detail page lists the rows other than the viewed
one, each with the approval state of its own digest under the policy of
the namespace, evaluated from the ADR's decisions
(:func:`app.domain.approval.evaluate`). The rows come from a read with
the caller's visibility, so at the published level they are published
rows only (ADR 0028).

Public API: :class:`SiblingInfo`, :func:`build_siblings`.
"""

import datetime
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app.domain.approval import (
    ApprovalStateCode,
    DecisionEventView,
    Policy,
    evaluate,
)
from app.services.approval_view import is_approvable
from app.storage.port import DecisionEvent, RecordState, StoredRecord

__all__ = ["SiblingInfo", "build_siblings"]


@dataclass(frozen=True, slots=True, kw_only=True)
class SiblingInfo:
    """
    One published or candidate row of the same ADR.

    Rows of one ADR share its namespace and UUID.

    :param namespace: The ADR's namespace.
    :param adr_uuid: The ADR's UUID (with :attr:`namespace`,
        :attr:`kind` and :attr:`ref`, the row key).
    :param kind: Published or candidate.
    :param source_id: Registration id.
    :param project: Project path.
    :param path: File path inside the project.
    :param ref: Branch/ref of the content.
    :param digest: Content digest.
    :param title: Display title.
    :param decision_date: Displayed decision date.
    :param decision_date_inferred: Whether the date is only inferred.
    :param approval_state: Approval state of this sibling's digest.
    :param approvable: Whether this sibling's content can be decided.
    """

    namespace: str
    adr_uuid: uuid.UUID
    kind: RecordState
    source_id: str
    project: str
    path: str
    ref: str
    digest: str
    title: str
    decision_date: datetime.date | None
    decision_date_inferred: bool
    approval_state: ApprovalStateCode
    approvable: bool


def build_siblings(
    record: StoredRecord,
    rows: Iterable[StoredRecord],
    policy: Policy | None,
    events: Iterable[DecisionEvent],
) -> tuple[SiblingInfo, ...]:
    """
    Build :class:`SiblingInfo` rows, each with its own approval state.

    :param record: The viewed row, which is not its own sibling.
    :param rows: Every row of the record's ADR.
    :param policy: The policy of the record's namespace, or ``None``.
    :param events: The ADR's decisions.
    :returns: The other rows.
    """
    views = [event.as_view() for event in events]
    return tuple(
        _sibling(row, policy, views) for row in rows if not row.is_row(record)
    )


def _sibling(
    sibling: StoredRecord,
    policy: Policy | None,
    events: Sequence[DecisionEventView],
) -> SiblingInfo:
    """Build one :class:`SiblingInfo` with its approval state."""
    approvable = is_approvable(sibling)
    return SiblingInfo(
        namespace=sibling.namespace,
        adr_uuid=sibling.adr_uuid,
        kind=sibling.kind,
        source_id=sibling.source_id,
        project=sibling.project,
        path=sibling.path,
        ref=sibling.ref,
        digest=sibling.digest,
        title=sibling.title,
        decision_date=sibling.decision_date,
        decision_date_inferred=sibling.decision_date_inferred,
        approval_state=evaluate(
            policy, events, sibling.digest, approvable, draft=sibling.draft
        ).state,
        approvable=approvable,
    )
