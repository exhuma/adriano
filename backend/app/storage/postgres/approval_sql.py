"""
The approval state of record rows as a SQL expression.

:func:`approval_join` mirrors :func:`app.domain.approval.evaluate` rule
by rule (see that module's docstring) as a set-based SQL expression
over ``decision_event``, so a filter on the state (such as "needs
approval") is applied before pagination:

0. ``record.draft`` is true -> ``draft``;
1. the space does not require approval -> ``not_required``;
2. the event for (ADR, current digest) is accepted -> ``accepted``;
3. that event is rejected -> ``rejected``;
4. an accepted event for the ADR exists (necessarily for another
   digest, because rules 2/3 did not apply) ->
   ``changed_since_acceptance``;
5. otherwise ``pending``.

Rule 0 reads the row alone and wraps every other rule. Each space
is decided under its own policy, passed as a mapping from space to
policy. Rule 1 depends only on that policy, so it is resolved in Python
and becomes a ``CASE`` on the row's space: spaces that need no approval
get ``not_required``, all others rules 2 to 5. When no space requires
approval, ``decision_event`` is not joined at all.
Rule 4 only counts the accepted events the caller may see
(:func:`~app.storage.postgres.visibility_sql.decisions_visible`), as the
detail page does: "changed since acceptance" must not tell a visitor
that a proposed text was accepted. The event of rules 2/3 is about the
text of the row itself, so whoever sees the row sees it.
A parity test compares this expression with the domain function on a
fixture set, with two spaces under different policies.

An ADR is its space and UUID: every join and probe below matches
both, so a decision in one space never counts for the same UUID in
another.

Rules 2/3 join ``decision_event`` on space, UUID and digest
directly: the unique constraint ``uq_decision_event_space_uuid_digest``
(one formal decision per ADR and content hash, see
``docs/developer/decisions/0006-content-digest-approval.rst``)
guarantees at most one event, so that event *is* the domain's "latest
event for the current digest" and the join never duplicates a record
row. Rule 4 is an ``EXISTS`` over the ADR's accepted events, which
PostgreSQL plans as a hashed subplan (one scan of the accepted events)
when many rows are evaluated and as per-row probes of
``uq_decision_event_space_uuid_digest`` (space and UUID prefix) for a
single page. This replaced two correlated ``ORDER BY ... LIMIT 1`` subqueries
that ran ~20,000 index probes per statement at 20,000 records and
whose cost estimate pushed PostgreSQL into ~0.4-0.8 s of JIT
compilation per statement (see ``docs/developer/performance.rst``); the new
statements cost far below ``jit_above_cost``, so JIT stays off without
any setting.
"""

from collections.abc import Mapping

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
from app.domain.visibility import Visibility
from app.storage.postgres.models import DecisionEventRow
from app.storage.postgres.visibility_sql import decisions_visible

DECISION: Table = DecisionEventRow.__table__  # type: ignore[assignment]

#: States for which :func:`app.domain.approval.evaluate` reports
#: ``needs_approval``.
NEEDS_APPROVAL_STATES: frozenset[ApprovalStateCode] = frozenset(
    {
        ApprovalStateCode.REJECTED,
        ApprovalStateCode.CHANGED_SINCE_ACCEPTANCE,
        ApprovalStateCode.PENDING,
    }
)


def approval_join(
    base: FromClause, policies: Mapping[str, Policy], visibility: Visibility
) -> tuple[FromClause, ColumnElement[str]]:
    """
    Join record rows to the evidence their approval state depends on.

    :param base: ``record`` or a subquery of it exposing ``space``,
        ``adr_uuid``, ``digest`` and ``draft``.
    :param policies: The policy of each space with rows in *base*.
    :param visibility: What the caller may see.
    :returns: The relation to select from (*base* itself when no
        space requires approval) and the state expression yielding
        an :class:`~app.domain.approval.ApprovalStateCode` value per
        row.
    """
    source, state = _policy_state(base, policies, visibility)
    draft = ApprovalStateCode.DRAFT.value
    return source, case((base.c.draft, draft), else_=state)


def _policy_state(
    base: FromClause, policies: Mapping[str, Policy], visibility: Visibility
) -> tuple[FromClause, ColumnElement[str]]:
    """
    Apply rule 1 per space, and rules 2 to 5 where approval is required.

    :param base: See :func:`approval_join`.
    :param policies: See :func:`approval_join`.
    :param visibility: See :func:`approval_join`.
    :returns: See :func:`approval_join` (without the draft rule).
    """
    not_required = literal(ApprovalStateCode.NOT_REQUIRED.value)
    exempt = sorted(
        ns for ns, policy in policies.items() if not policy.required
    )
    if len(exempt) == len(policies):
        return base, not_required
    source, decided = _decided_state(base, visibility)
    if not exempt:
        return source, decided
    return source, case((base.c.space.in_(exempt), not_required), else_=decided)


def _decided_state(
    base: FromClause, visibility: Visibility
) -> tuple[FromClause, ColumnElement[str]]:
    """
    Apply rules 2 to 5 of the module docstring (approval required).

    :param base: See :func:`approval_join`.
    :param visibility: See :func:`approval_join`.
    :returns: *base* joined to the decision for its current digest, and
        the state expression.
    """
    current = DECISION.alias("current_decision")
    accepted = DECISION.alias("accepted_decision")
    accepted_any = exists().where(
        accepted.c.space == base.c.space,
        accepted.c.adr_uuid == base.c.adr_uuid,
        accepted.c.action == DecisionAction.ACCEPTED.value,
        decisions_visible(accepted, visibility),
    )
    joined = base.outerjoin(
        current,
        and_(
            current.c.space == base.c.space,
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
