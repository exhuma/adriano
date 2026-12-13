"""
The approval state of record rows as a SQL expression.

:func:`approval_join` mirrors :func:`app.domain.approval.evaluate` rule
by rule (see that module's docstring) as a set-based SQL expression
over ``decision_event``, so a filter on the state (such as "needs
approval") is applied before pagination:

0. ``record.draft`` is true -> ``draft``;
1. no valid policy -> ``policy_missing``;
2. policy not required -> ``not_required``;
3. the event for (ADR, current digest) is accepted -> ``accepted``;
4. that event is rejected -> ``rejected``;
5. an accepted event for the ADR exists (necessarily for another
   digest, because rules 3/4 did not apply) ->
   ``changed_since_acceptance``;
6. otherwise ``pending``.

Rule 0 reads the row alone and wraps every other rule. Rules 1 and 2
depend only on the policy and are resolved in Python to a constant. A
parity test compares this expression with the domain function on a
fixture set.

An ADR is its namespace and UUID: every join and probe below matches
both, so a decision in one namespace never counts for the same UUID in
another.

Rules 3/4 join ``decision_event`` on namespace, UUID and digest
directly: the unique constraint ``uq_decision_event_ns_uuid_digest``
(one formal decision per ADR and content hash, see
``docs/developer/decisions/0006-content-digest-approval.rst``)
guarantees at most one event, so that event *is* the domain's "latest
event for the current digest" and the join never duplicates a record
row. Rule 5 is an ``EXISTS`` over the ADR's accepted events, which
PostgreSQL plans as a hashed subplan (one scan of the accepted events)
when many rows are evaluated and as per-row probes of
``uq_decision_event_ns_uuid_digest`` (namespace and UUID prefix) for a
single page. This replaced two correlated ``ORDER BY ... LIMIT 1`` subqueries
that ran ~20,000 index probes per statement at 20,000 records and
whose cost estimate pushed PostgreSQL into ~0.4-0.8 s of JIT
compilation per statement (see ``docs/developer/performance.rst``); the new
statements cost far below ``jit_above_cost``, so JIT stays off without
any setting.

Public API: :data:`NEEDS_APPROVAL_STATES`, :func:`approval_join`.
"""

from sqlalchemy import (
    ColumnElement,
    FromClause,
    Table,
    and_,
    case,
    exists,
    literal,
)

from app.domain.approval import ApprovalStateCode, DecisionAction, Policy
from app.storage.postgres.models import DecisionEventRow

DECISION: Table = DecisionEventRow.__table__  # type: ignore[assignment]

#: States for which :func:`app.domain.approval.evaluate` reports
#: ``needs_approval``.
NEEDS_APPROVAL_STATES: frozenset[ApprovalStateCode] = frozenset(
    {
        ApprovalStateCode.POLICY_MISSING,
        ApprovalStateCode.REJECTED,
        ApprovalStateCode.CHANGED_SINCE_ACCEPTANCE,
        ApprovalStateCode.PENDING,
    }
)


def approval_join(
    base: FromClause, policy: Policy | None
) -> tuple[FromClause, ColumnElement[str]]:
    """
    Join record rows to the evidence their approval state depends on.

    :param base: ``record`` or a subquery of it exposing ``namespace``,
        ``adr_uuid``, ``digest`` and ``draft``.
    :param policy: The configured policy, or ``None`` if missing or
        invalid.
    :returns: The relation to select from (*base* itself when the
        policy alone decides the state) and the state expression
        yielding an :class:`~app.domain.approval.ApprovalStateCode`
        value per row.
    """
    source, state = _decided_state(base, policy)
    draft = ApprovalStateCode.DRAFT.value
    return source, case((base.c.draft, draft), else_=state)


def _decided_state(
    base: FromClause, policy: Policy | None
) -> tuple[FromClause, ColumnElement[str]]:
    """
    Apply rules 1 to 6 of the module docstring (everything but drafts).

    :param base: See :func:`approval_join`.
    :param policy: See :func:`approval_join`.
    :returns: See :func:`approval_join`.
    """
    if policy is None:
        return base, literal(ApprovalStateCode.POLICY_MISSING.value)
    if not policy.required:
        return base, literal(ApprovalStateCode.NOT_REQUIRED.value)
    current = DECISION.alias("current_decision")
    accepted = DECISION.alias("accepted_decision")
    accepted_any = exists().where(
        accepted.c.namespace == base.c.namespace,
        accepted.c.adr_uuid == base.c.adr_uuid,
        accepted.c.action == DecisionAction.ACCEPTED.value,
    )
    joined = base.outerjoin(
        current,
        and_(
            current.c.namespace == base.c.namespace,
            current.c.adr_uuid == base.c.adr_uuid,
            current.c.digest == base.c.digest,
        ),
    )
    state = case(
        (
            current.c.action == DecisionAction.ACCEPTED.value,
            ApprovalStateCode.ACCEPTED.value,
        ),
        (
            current.c.action == DecisionAction.REJECTED.value,
            ApprovalStateCode.REJECTED.value,
        ),
        (
            accepted_any,
            ApprovalStateCode.CHANGED_SINCE_ACCEPTANCE.value,
        ),
        else_=ApprovalStateCode.PENDING.value,
    )
    return joined, state
