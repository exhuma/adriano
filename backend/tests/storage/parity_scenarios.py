"""
The approval scenarios of the parity tests, and how they are stored.

Every scenario gets its own ADR UUID (:func:`scenario_uuid`).
:func:`store_scenarios` stores the rows and decision events of
:data:`SCENARIOS` (single published rows), :data:`MULTI_ROW` (ADRs with
candidates), :data:`ERRATA` (published errata) and :data:`DRAFTS`
(draft rows); each table names the approval state the domain expects
under a required policy. :data:`POLICIES` names the policy mappings
the tests run under: each namespace has its own policy. The tests are
in ``tests/storage/test_approval_parity.py``.

Everything is stored in namespace ``test`` (registration ``central``).
The ADRs of :data:`MIRRORED` are also copied into a second namespace
(registration ``remote``) with the same UUIDs and content, so the same
digests, and every copy's digest is accepted there: a decision that
crossed namespaces would change a state on one side or the other.
"""

import dataclasses
import uuid

from app.domain.approval import DecisionAction, Policy
from app.domain.identity import AdrId
from app.domain.values import Links, RecordKind
from app.storage.port import (
    CatalogStore,
    NewDecision,
    RecordState,
    RecordWrite,
)
from tests.storage.conftest import NAMESPACES, put_record

A = DecisionAction.ACCEPTED
R = DecisionAction.REJECTED

#: name -> (events as (digest label, action), expected required state).
#: Digest labels: "cur" is the published content, "old"/"old2" other
#: revisions of the same ADR. Events are appended in list order.
SCENARIOS: dict[str, tuple[list[tuple[str, DecisionAction]], str]] = {
    "none": ([], "pending"),
    "accepted": ([("cur", A)], "accepted"),
    "rejected": ([("cur", R)], "rejected"),
    "changed": ([("old", A)], "changed_since_acceptance"),
    "old_rejected_only": ([("old", R)], "pending"),
    "old_accepted_cur_rejected": ([("old", A), ("cur", R)], "rejected"),
    "cur_accepted_old_rejected": ([("old", R), ("cur", A)], "accepted"),
    "accepted_then_rejected_other": (
        [("old", A), ("old2", R)],
        "changed_since_acceptance",
    ),
    "rejected_then_accepted_other": (
        [("old", R), ("old2", A)],
        "changed_since_acceptance",
    ),
    "two_old_rejected": ([("old", R), ("old2", R)], "pending"),
    "three_digests_cur_accepted": (
        [("old", A), ("old2", R), ("cur", A)],
        "accepted",
    ),
    "three_digests_cur_rejected": (
        [("old", R), ("old2", A), ("cur", R)],
        "rejected",
    ),
}

#: ADRs with several rows. name -> (rows as ref -> content label,
#: events as (content label, action), expected required state per ref).
#: Ref "main" is the published row, any other ref a candidate.
MULTI_ROW: dict[
    str,
    tuple[
        dict[str, str],
        list[tuple[str, DecisionAction]],
        dict[str, str],
    ],
] = {
    "candidate_accepted_published_diverged": (
        {"main": "pub", "feature": "cand"},
        [("cand", A)],
        {"main": "changed_since_acceptance", "feature": "accepted"},
    ),
    "published_rejected_candidate_accepted": (
        {"main": "pub", "feature": "cand"},
        [("pub", R), ("cand", A)],
        {"main": "rejected", "feature": "accepted"},
    ),
    "published_accepted_candidate_undecided": (
        {"main": "pub", "feature": "cand"},
        [("pub", A)],
        {"main": "accepted", "feature": "changed_since_acceptance"},
    ),
    "competing_candidates": (
        {"main": "pub", "feature-a": "a", "feature-b": "b"},
        [("a", A), ("b", R)],
        {
            "main": "changed_since_acceptance",
            "feature-a": "accepted",
            "feature-b": "rejected",
        },
    ),
    "candidate_only_rejected": (
        {"feature": "cand"},
        [("cand", R)],
        {"feature": "rejected"},
    ),
    "promoted": (
        {"main": "same", "feature": "same"},
        [("same", A)],
        {"main": "accepted", "feature": "accepted"},
    ),
}

#: Published errata. name -> (events on the current
#: content, expected required state).
ERRATA: dict[str, tuple[list[DecisionAction], str]] = {
    "erratum_reported": ([], "pending"),
    "erratum_verified": ([A], "accepted"),
    "erratum_rejected": ([R], "rejected"),
}

#: ADRs with draft rows. name -> (rows as ref -> (content label,
#: draft), events as (content label, action), expected required state
#: per ref). A label without a row ("old") is another revision.
DRAFTS: dict[
    str,
    tuple[
        dict[str, tuple[str, bool]],
        list[tuple[str, DecisionAction]],
        dict[str, str],
    ],
] = {
    "draft_undecided": ({"main": ("pub", True)}, [], {"main": "draft"}),
    "draft_after_acceptance": (
        {"main": ("pub", True)},
        [("old", A)],
        {"main": "draft"},
    ),
    "draft_with_decided_digest": (
        {"main": ("pub", True)},
        [("pub", A)],
        {"main": "draft"},
    ),
    "draft_candidate_of_accepted": (
        {"main": ("pub", False), "feature": ("cand", True)},
        [("pub", A)],
        {"main": "accepted", "feature": "draft"},
    ),
    "draft_candidate_rejected": (
        {"feature": ("cand", True)},
        [("cand", R)],
        {"feature": "draft"},
    ),
}

#: Namespace of the scenarios.
NAMESPACE = NAMESPACES["central"]
#: Registration and namespace of the copies of :data:`MIRRORED`.
MIRROR_SOURCE = "remote"
MIRROR_NAMESPACE = NAMESPACES[MIRROR_SOURCE]
#: Scenarios copied into the second namespace.
MIRRORED = (*SCENARIOS, *MULTI_ROW)

#: Search hits per ``state`` filter: one row per ADR (the published row,
#: else the newest candidate; with ``state=candidate`` the newest
#: candidate of every ADR that has one), in both namespaces.
_ROW_SETS = [rows for rows, _, _ in (*MULTI_ROW.values(), *DRAFTS.values())]
_MULTI_ROW_SETS = [rows for rows, _, _ in MULTI_ROW.values()]
ADR_COUNT = len(SCENARIOS) + len(ERRATA) + len(_ROW_SETS) + len(MIRRORED)
PUBLISHED_COUNT = (
    2 * len(SCENARIOS)
    + len(ERRATA)
    + sum("main" in rows for rows in (*_ROW_SETS, *_MULTI_ROW_SETS))
)
CANDIDATE_COUNT = sum(
    any(ref != "main" for ref in rows)
    for rows in (*_ROW_SETS, *_MULTI_ROW_SETS)
)
EXPECTED_TOTAL = {
    None: ADR_COUNT,
    RecordState.PUBLISHED: PUBLISHED_COUNT,
    RecordState.CANDIDATE: CANDIDATE_COUNT,
}

_BOARD = Policy(id="board", version=1)
_SECOND_BOARD = Policy(id="second-board", version=2)
_OPEN = Policy(id="open", version=1, required=False)

#: Policy mappings by ``<policy of NAMESPACE>/<policy of the mirror>``:
#: ``missing`` maps the namespace to ``None``, ``absent`` leaves it out
#: (both mean no valid policy). The uniform mappings keep one rule for
#: every row; the mixed ones put each namespace under another rule,
#: with and without the decision join.
POLICIES: dict[str, dict[str, Policy | None]] = {
    "absent/absent": {},
    "not_required/not_required": {NAMESPACE: _OPEN, MIRROR_NAMESPACE: _OPEN},
    "required/required": {NAMESPACE: _BOARD, MIRROR_NAMESPACE: _SECOND_BOARD},
    "required/absent": {NAMESPACE: _BOARD},
    "not_required/required": {NAMESPACE: _OPEN, MIRROR_NAMESPACE: _BOARD},
    "missing/not_required": {NAMESPACE: None, MIRROR_NAMESPACE: _OPEN},
}

#: The mapping that puts every scenario under a required policy.
REQUIRED = POLICIES["required/required"]


def scenario_uuid(name: str) -> uuid.UUID:
    """
    Derive the stable UUID of a scenario's ADR.

    :param name: Scenario name.
    :returns: The UUID.
    """
    return uuid.uuid5(uuid.NAMESPACE_URL, name)


def scenario_id(name: str) -> AdrId:
    """
    Identify a scenario's ADR in :data:`NAMESPACE`.

    :param name: Scenario name.
    :returns: The identity.
    """
    return AdrId(NAMESPACE, scenario_uuid(name))


def _decide(
    store: CatalogStore, adr_uuid: uuid.UUID, digest: str, action: str
) -> None:
    """
    Append one decision in :data:`NAMESPACE`.

    :param store: Store.
    :param adr_uuid: Decided ADR.
    :param digest: Digest.
    :param action: Action value.
    """
    _append(store, AdrId(NAMESPACE, adr_uuid), digest, DecisionAction(action))


def _append(
    store: CatalogStore, adr: AdrId, digest: str, action: DecisionAction
) -> None:
    """
    Append one decision.

    :param store: Store.
    :param adr: Decided ADR.
    :param digest: Digest.
    :param action: The action.
    """
    store.append_decision(
        NewDecision(
            namespace=adr.namespace,
            adr_uuid=adr.uuid,
            digest=digest,
            action=action,
            actor_issuer="iss",
            actor_subject="sub",
            actor_display=None,
            actor_email=None,
            comment=None,
            policy_id="global",
            policy_version=1,
        )
    )


def _store_single(store: CatalogStore) -> None:
    """
    Store one published record plus its events per :data:`SCENARIOS`.

    :param store: Store in the current unit of work.
    """
    for name, (events, _) in SCENARIOS.items():
        adr_uuid = scenario_uuid(name)
        digests = {
            label: put_record(
                store, adr_uuid=adr_uuid, body=f"{label} {name}"
            ).digest
            for label in ("old", "old2")
        }
        cur = put_record(
            store, adr_uuid=adr_uuid, path=f"{name}.md", title=name
        )
        store.upsert_published(cur)
        digests["cur"] = cur.digest
        for label, action in events:
            _decide(store, adr_uuid, digests[label], action)


def _store_multi(store: CatalogStore) -> None:
    """
    Store the rows and events of every :data:`MULTI_ROW` ADR.

    Rows carry the title ``<name>/<content label>`` and the body word
    ``divergent``, so rows with one label have identical content.

    :param store: Store in the current unit of work.
    """
    for name, (rows, events, _) in MULTI_ROW.items():
        digests: dict[str, str] = {}
        for ref, label in rows.items():
            write = put_record(
                store,
                adr_uuid=scenario_uuid(name),
                path=f"{name}.md",
                ref=ref,
                title=f"{name}/{label}",
                body=f"divergent {label}",
            )
            if ref == "main":
                store.upsert_published(write)
            else:
                store.upsert_candidate(write)
            digests[label] = write.digest
        for label, action in events:
            _decide(store, scenario_uuid(name), digests[label], action)


def _store_errata(store: CatalogStore) -> None:
    """
    Store the published erratum rows of :data:`ERRATA`.

    Each corrects the "none" scenario and carries the body word
    ``divergent``, so text queries reach them too.

    :param store: Store in the current unit of work.
    """
    for name, (actions, _) in ERRATA.items():
        write = dataclasses.replace(
            put_record(
                store,
                adr_uuid=scenario_uuid(name),
                path=f"errata/{name}.md",
                title=name,
                body=f"divergent {name}",
            ),
            record_kind=RecordKind.ERRATUM,
            links=Links(corrects=scenario_id("none")),
        )
        store.upsert_published(write)
        for action in actions:
            _decide(store, write.adr_uuid, write.digest, action)


def _store_drafts(store: CatalogStore) -> None:
    """
    Store the rows and events of every :data:`DRAFTS` ADR.

    Rows carry the title ``<name>/<content label>`` and the body word
    ``divergent``, like :func:`_store_multi`.

    :param store: Store in the current unit of work.
    """
    for name, (rows, events, _) in DRAFTS.items():
        adr_uuid = scenario_uuid(name)
        digests: dict[str, str] = {}
        for ref, (label, draft) in rows.items():
            write = put_record(
                store,
                adr_uuid=adr_uuid,
                path=f"{name}.md",
                ref=ref,
                title=f"{name}/{label}",
                body=f"divergent {label} draft={draft}",
            )
            write = dataclasses.replace(write, draft=draft)
            if ref == "main":
                store.upsert_published(write)
            else:
                store.upsert_candidate(write)
            digests[label] = write.digest
        for label, action in events:
            if label not in digests:
                other = put_record(store, adr_uuid=adr_uuid, body=label)
                digests[label] = other.digest
            _decide(store, adr_uuid, digests[label], action)


def _store_mirror(store: CatalogStore) -> None:
    """
    Copy the :data:`MIRRORED` ADRs into the second namespace.

    Each copy keeps its UUID, content and digest; every copied digest
    is accepted in the second namespace (see the module docstring).

    :param store: Store in the current unit of work.
    """
    for name in MIRRORED:
        accepted: set[str] = set()
        for row in store.list_records(scenario_id(name)):
            fields = dataclasses.fields(RecordWrite)
            copy = RecordWrite(
                **{field.name: getattr(row, field.name) for field in fields}
            )
            copy = dataclasses.replace(
                copy, source_id=MIRROR_SOURCE, namespace=MIRROR_NAMESPACE
            )
            if row.kind is RecordState.PUBLISHED:
                store.upsert_published(copy)
            else:
                store.upsert_candidate(copy)
            if copy.digest not in accepted:
                _append(store, copy.id, copy.digest, A)
                accepted.add(copy.digest)


def store_scenarios(store: CatalogStore) -> None:
    """
    Store every scenario of this module, then the mirrored copies.

    Needs the ``remote`` registration (the ``second_namespace``
    fixture).

    :param store: Store in the current unit of work.
    """
    _store_single(store)
    _store_multi(store)
    _store_errata(store)
    _store_drafts(store)
    _store_mirror(store)
