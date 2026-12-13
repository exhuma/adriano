"""
Decision events at the published level: the outcome without the people.

Namespace ``second`` (registration ``remote``) is read at the published
level, namespace ``test`` fully. Both hold a decision on a published
ADR whose reviewer, comment and provenance are canaries. At the
published level the store must return the digest, action, time and
policy of a decision and ``NULL`` for every column of
``decision_event`` that is not in
:data:`~app.storage.postgres.events.PUBLIC_COLUMNS`, in the rows the
database sends (captured before conversion), so Python never holds
the redacted values. The columns are taken from the table, not from a
list of redacted ones, so a column added later is checked too.
Decisions of an ADR without a published row stay hidden at that level.
"""

import uuid
from typing import Any

import pytest

from app.domain.approval import DecisionAction
from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.storage.port import CatalogStore, DecisionEvent, NewDecision
from app.storage.postgres import convert
from app.storage.postgres.events import DECISION, PUBLIC_COLUMNS
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import put_record

SECOND = "second"
PUBLIC_ADR = AdrId(SECOND, uuid.UUID("7ed0c7ed-0000-4000-8000-000000000001"))
PROPOSED_ADR = AdrId(SECOND, uuid.UUID("7ed0c7ed-0000-4000-8000-000000000002"))
READ_ADR = AdrId("test", uuid.UUID("7ed0c7ed-0000-4000-8000-000000000003"))
CANARY = "REVIEWER-CANARY"

PUBLISHED_ONLY = Visibility(published=frozenset({SECOND}))
MIXED = Visibility(full=frozenset({"test"}), published=frozenset({SECOND}))

pytestmark = pytest.mark.usefixtures("second_namespace")


def _decide(store: CatalogStore, adr: AdrId, digest: str) -> DecisionEvent:
    """
    Accept a digest, with a canary in every column that is redacted.

    :param store: Store of the unit of work.
    :param adr: Decided ADR.
    :param digest: Decided digest.
    :returns: The stored event.
    """
    return store.append_decision(
        NewDecision(
            namespace=adr.namespace,
            adr_uuid=adr.uuid,
            digest=digest,
            action=DecisionAction.ACCEPTED,
            actor_issuer=f"https://{CANARY}.example.com",
            actor_subject=f"{CANARY}-subject",
            actor_display=f"{CANARY} display",
            actor_email=f"{CANARY}@example.com",
            comment=f"{CANARY} comment",
            policy_id="global",
            policy_version=2,
            provenance={"ref": f"{CANARY}-ref"},
        )
    )


@pytest.fixture
def decided(provider: PostgresStoreProvider) -> PostgresStoreProvider:
    """
    Decide a published ADR of each namespace and a proposed one.

    :param provider: Store provider on the clean test database.
    :returns: The provider.
    """
    sources = (
        (PUBLIC_ADR, "remote", True),
        (PROPOSED_ADR, "remote", False),
        (READ_ADR, "central", True),
    )
    with provider.unit_of_work() as store:
        for adr, source_id, published in sources:
            write = put_record(
                store,
                source_id=source_id,
                adr_uuid=adr.uuid,
                path=f"doc/{adr.uuid}.md",
            )
            if published:
                store.upsert_published(write)
            else:
                store.upsert_candidate(write)
            _decide(store, adr, write.digest)
    return provider


@pytest.fixture
def received(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """
    Record every ``decision_event`` row before it is converted.

    :param monkeypatch: Pytest monkeypatch.
    :returns: The rows, filled as reads run.
    """
    rows: list[dict[str, Any]] = []
    original = convert.decision_event

    def capture(row: Any) -> DecisionEvent:
        rows.append(dict(row))
        return original(row)

    monkeypatch.setattr(convert, "decision_event", capture)
    return rows


def _read_both(
    provider: PostgresStoreProvider, visibility: Visibility
) -> tuple[list[DecisionEvent], list[DecisionEvent]]:
    """
    Read the decisions of every test ADR with both reads.

    :param provider: Store provider.
    :param visibility: The caller's visibility.
    :returns: What ``list_decisions`` returns for :data:`PUBLIC_ADR` and
        what ``list_decisions_for`` returns for all three ADRs.
    """
    ids = [PUBLIC_ADR, PROPOSED_ADR, READ_ADR]
    with provider.unit_of_work() as store:
        one = store.list_decisions(PUBLIC_ADR, visibility=visibility)
        several = store.list_decisions_for(ids, visibility=visibility)
    return one, several


def test_published_level_receives_null_reviewer_columns(
    decided: PostgresStoreProvider, received: list[dict[str, Any]]
) -> None:
    """Ensure the rows from the database hold no redacted value."""
    redacted = set(DECISION.c.keys()) - PUBLIC_COLUMNS

    _read_both(decided, PUBLISHED_ONLY)

    assert len(received) == 2
    for row in received:
        assert {name: row[name] for name in redacted} == dict.fromkeys(redacted)
        assert CANARY not in repr(row)


def test_published_level_keeps_the_outcome(
    decided: PostgresStoreProvider,
) -> None:
    """Ensure the digest, action, time and policy stay readable."""
    with decided.unit_of_work() as store:
        stored = store.list_decisions(
            PUBLIC_ADR, visibility=Visibility.internal([SECOND])
        )

    one, several = _read_both(decided, PUBLISHED_ONLY)

    assert one == several
    [event] = one
    [original] = stored
    assert (event.id, event.digest, event.action, event.created_at) == (
        original.id,
        original.digest,
        original.action,
        original.created_at,
    )
    assert (event.policy_id, event.policy_version) == ("global", 2)
    assert event.as_view() == original.as_view()
    assert (
        event.actor_issuer,
        event.actor_subject,
        event.actor_display,
        event.actor_email,
        event.comment,
        event.provenance,
    ) == (None, None, None, None, None, None)


def test_redaction_follows_the_level_of_each_namespace(
    decided: PostgresStoreProvider,
) -> None:
    """Ensure one read redacts the published level and keeps the full one."""
    _one, several = _read_both(decided, MIXED)

    by_adr = {event.adr_id: event for event in several}
    assert set(by_adr) == {PUBLIC_ADR, READ_ADR}
    assert by_adr[PUBLIC_ADR].comment is None
    assert by_adr[READ_ADR].comment == f"{CANARY} comment"
    assert by_adr[READ_ADR].provenance == {"ref": f"{CANARY}-ref"}


def test_published_level_hides_decisions_of_proposed_adrs(
    decided: PostgresStoreProvider,
) -> None:
    """Ensure an ADR without a published row shows no decision."""
    with decided.unit_of_work() as store:
        hidden = store.list_decisions(PROPOSED_ADR, visibility=PUBLISHED_ONLY)
        full = store.list_decisions(
            PROPOSED_ADR, visibility=Visibility.internal([SECOND])
        )

    assert hidden == []
    assert [event.comment for event in full] == [f"{CANARY} comment"]
