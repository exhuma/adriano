"""Tests for relationship resolution (``app.domain.relationships``)."""

import uuid

import pytest

from app.domain.identity import AdrId
from app.domain.issues import IssueCode, Severity
from app.domain.relationships import (
    DisplayStatus,
    HiddenLink,
    InboundType,
    LinkScope,
    RecordSummary,
    RelationshipIndex,
    RelationshipView,
    ResolvedLink,
)
from app.domain.values import Links, LinkType, RecordKind
from app.domain.visibility import Visibility

NS = "test"
OLD = AdrId(NS, uuid.UUID("00000000-0000-4000-8000-000000000001"))
NEW = AdrId(NS, uuid.UUID("00000000-0000-4000-8000-000000000002"))
FIX = AdrId(NS, uuid.UUID("00000000-0000-4000-8000-000000000003"))
GONE = AdrId(NS, uuid.UUID("00000000-0000-4000-8000-0000000000ff"))

#: The ADR with :data:`OLD`'s UUID in another space.
OLD_ELSEWHERE = AdrId("elsewhere", OLD.uuid)

#: Every space of these tests, all configured.
SPACES = frozenset({NS, "elsewhere"})

#: A reader of every space of these tests.
READS_EVERYTHING = LinkScope(Visibility.internal(SPACES), SPACES)

#: A reader of :data:`NS` only, with ``elsewhere`` configured.
READER_OF_NS = LinkScope(Visibility.internal([NS]), SPACES)


def summary(
    adr_id: AdrId,
    *,
    links: Links | None = None,
    kind: RecordKind = RecordKind.DECISION,
) -> RecordSummary:
    """
    Build a record summary for tests.

    :param adr_id: Record identity.
    :param links: Outbound links.
    :param kind: Record kind.
    :returns: The summary.
    """
    return RecordSummary(
        adr_id=adr_id, links=links or Links(), record_kind=kind
    )


def resolve(
    summaries: list[RecordSummary], adr_id: AdrId, scope: LinkScope
) -> RelationshipView:
    """
    Index summaries without hidden links and view one record.

    :param summaries: The records to resolve against.
    :param adr_id: The record to view.
    :param scope: The reader's scope.
    :returns: Its view.
    :raises KeyError: If *adr_id* is not among *summaries*.
    """
    return RelationshipIndex(summaries, ()).view(adr_id, scope)


def test_obsoletes_resolves_and_derives_status() -> None:
    """Ensure an obsoleted decision shows the replacing record inbound."""
    old = summary(OLD)
    new = summary(NEW, links=Links(obsoletes=(OLD,)))
    index = RelationshipIndex([old, new], ())

    view = index.view(OLD, READS_EVERYTHING)

    assert view.status is DisplayStatus.OBSOLETED
    assert [(i.link_type, i.source) for i in view.inbound] == [
        (InboundType.OBSOLETED_BY, NEW)
    ]
    assert index.view(NEW, READS_EVERYTHING).outbound[0].resolved


def test_updates_derives_updated_status() -> None:
    """Ensure an updated decision has status ``updated``."""
    old = summary(OLD)
    new = summary(NEW, links=Links(updates=(OLD,)))

    view = resolve([old, new], OLD, READS_EVERYTHING)

    assert view.status is DisplayStatus.UPDATED
    assert [(i.link_type, i.source) for i in view.inbound] == [
        (InboundType.UPDATED_BY, NEW)
    ]


def test_obsoleted_wins_over_updated() -> None:
    """Ensure obsolescence takes precedence over updates for status."""
    old = summary(OLD)
    upd = summary(NEW, links=Links(updates=(OLD,)))
    rep = summary(FIX, links=Links(obsoletes=(OLD,)))

    view = resolve([old, upd, rep], OLD, READS_EVERYTHING)

    assert view.status is DisplayStatus.OBSOLETED


def test_unlinked_record_is_active() -> None:
    """Ensure a record nobody links to is active."""
    view = resolve([summary(OLD)], OLD, READS_EVERYTHING)

    assert view.status is DisplayStatus.ACTIVE
    assert view.issues == ()


def test_errata_found_by_reverse_corrects() -> None:
    """Ensure errata are listed on the decision they correct."""
    old = summary(OLD)
    fix = summary(FIX, links=Links(corrects=OLD), kind=RecordKind.ERRATUM)

    view = resolve([old, fix], OLD, READS_EVERYTHING)

    assert view.errata == (FIX,)
    assert view.status is DisplayStatus.ACTIVE


def test_corrects_link_of_a_decision_is_not_an_erratum() -> None:
    """Ensure only erratum records count as errata of their target."""
    old = summary(OLD)
    other = summary(NEW, links=Links(corrects=OLD))

    assert resolve([old, other], OLD, READS_EVERYTHING).errata == ()


def test_missing_target_is_reported() -> None:
    """Ensure a link to an unknown UUID yields ``missing_target``."""
    new = summary(NEW, links=Links(obsoletes=(GONE,)))

    view = resolve([new], NEW, READS_EVERYTHING)

    assert not view.outbound[0].resolved
    [issue] = view.issues
    assert (issue.code, issue.severity) == (
        IssueCode.MISSING_TARGET,
        Severity.WARNING,
    )
    assert str(GONE.uuid) in issue.message
    assert str(GONE) not in issue.message


def test_self_link_is_not_resolved() -> None:
    """Ensure a record never resolves a link to itself."""
    new = summary(NEW, links=Links(updates=(NEW,)))

    view = resolve([new], NEW, READS_EVERYTHING)

    assert not view.outbound[0].resolved
    assert view.inbound == ()


def test_link_resolves_by_identity() -> None:
    """Ensure a target resolves by its space and UUID."""
    new = summary(NEW, links=Links(updates=(OLD,), obsoletes=(FIX,)))
    index = RelationshipIndex([summary(OLD), summary(FIX), new], ())

    view = index.view(NEW, READS_EVERYTHING)

    assert [(link.target, link.resolved) for link in view.outbound] == [
        (OLD, True),
        (FIX, True),
    ]
    assert view.issues == ()


def test_link_never_resolves_to_the_same_uuid_elsewhere() -> None:
    """Ensure a link stays in its space: same UUID is another ADR."""
    new = summary(NEW, links=Links(obsoletes=(OLD,)))
    index = RelationshipIndex([summary(OLD_ELSEWHERE), new], ())

    outbound = index.view(NEW, READS_EVERYTHING).outbound
    elsewhere = index.view(OLD_ELSEWHERE, READS_EVERYTHING)

    assert [(link.target, link.resolved) for link in outbound] == [(OLD, False)]
    assert elsewhere.inbound == ()
    assert elsewhere.status is DisplayStatus.ACTIVE


def test_same_uuid_in_two_spaces_is_two_records() -> None:
    """Ensure the index keeps one summary per space for one UUID."""
    index = RelationshipIndex([summary(OLD), summary(OLD_ELSEWHERE)], ())

    views = (
        index.view(OLD, READS_EVERYTHING),
        index.view(OLD_ELSEWHERE, READS_EVERYTHING),
    )

    assert [view.adr_id for view in views] == [OLD, OLD_ELSEWHERE]


def test_missing_target_in_another_space_is_qualified() -> None:
    """Ensure a missing target of another space names that space."""
    new = summary(NEW, links=Links(updates=(OLD_ELSEWHERE,)))

    view = resolve([new], NEW, READS_EVERYTHING)

    [issue] = view.issues
    assert str(OLD_ELSEWHERE) in issue.message


def test_two_summaries_for_one_uuid_are_refused() -> None:
    """Ensure the index refuses two summaries of the same ADR."""
    with pytest.raises(ValueError):
        RelationshipIndex([summary(OLD), summary(OLD, links=Links())], ())


def test_outbound_preserves_link_types() -> None:
    """Ensure outbound links keep their authored relationship types."""
    old = summary(OLD)
    new = summary(NEW, links=Links(updates=(OLD,), obsoletes=(OLD,)))

    view = resolve([old, new], NEW, READS_EVERYTHING)

    assert [link.link_type for link in view.outbound] == [
        LinkType.UPDATES,
        LinkType.OBSOLETES,
    ]


def test_unknown_uuid_raises_key_error() -> None:
    """Ensure viewing a UUID outside the index fails loudly."""
    with pytest.raises(KeyError):
        resolve([summary(OLD)], NEW, READS_EVERYTHING)


def test_draft_obsoletes_leaves_the_target_active() -> None:
    """Ensure a draft's ``obsoletes`` does not change the status."""
    old = summary(OLD)
    draft = RecordSummary(NEW, Links(obsoletes=(OLD,)), draft=True)

    view = resolve([old, draft], OLD, READS_EVERYTHING)

    assert view.status is DisplayStatus.ACTIVE


def test_draft_link_is_listed_as_dormant() -> None:
    """Ensure a draft's link is still listed, marked dormant."""
    old = summary(OLD)
    draft = RecordSummary(NEW, Links(updates=(OLD,)), draft=True)

    view = resolve([old, draft], OLD, READS_EVERYTHING)

    assert [(i.source, i.dormant) for i in view.inbound] == [(NEW, True)]


def test_draft_obsoletes_does_not_hide_a_final_update() -> None:
    """Ensure links of final records still count beside dormant ones."""
    old = summary(OLD)
    draft = RecordSummary(NEW, Links(obsoletes=(OLD,)), draft=True)
    final = summary(FIX, links=Links(updates=(OLD,)))

    view = resolve([old, draft, final], OLD, READS_EVERYTHING)

    assert view.status is DisplayStatus.UPDATED


# -- readers ----------------------------------------------------------------


def test_link_to_a_hidden_space_is_a_restricted_placeholder() -> None:
    """Ensure a hidden target is neither resolved nor reported missing."""
    new = summary(NEW, links=Links(updates=(OLD_ELSEWHERE,), obsoletes=(GONE,)))
    index = RelationshipIndex([summary(OLD_ELSEWHERE), new], ())

    view = index.view(NEW, READER_OF_NS)

    assert view.outbound == (
        ResolvedLink(LinkType.UPDATES, OLD_ELSEWHERE, False, restricted=True),
        ResolvedLink(LinkType.OBSOLETES, GONE, False),
    )
    assert [issue.code for issue in view.issues] == [IssueCode.MISSING_TARGET]
    assert index.view(NEW, READS_EVERYTHING).outbound[0].resolved


def test_link_into_a_published_only_space_resolves() -> None:
    """Ensure a reader of published rows only may follow a link there."""
    reader = LinkScope(
        Visibility(full=frozenset({NS}), published=frozenset({"elsewhere"})),
        SPACES,
    )
    new = summary(NEW, links=Links(updates=(OLD_ELSEWHERE,)))

    view = resolve([summary(OLD_ELSEWHERE), new], NEW, reader)

    assert view.outbound == (
        ResolvedLink(LinkType.UPDATES, OLD_ELSEWHERE, True),
    )


def test_link_to_an_unknown_space_is_flagged() -> None:
    """Ensure a reader of every space learns it is not configured."""
    target = AdrId("nowhere", GONE.uuid)
    new = summary(NEW, links=Links(updates=(target,)))

    view = resolve([new], NEW, READS_EVERYTHING)

    [issue] = view.issues
    assert issue.code is IssueCode.UNKNOWN_SPACE
    assert issue.severity is Severity.WARNING
    assert "`nowhere`" in issue.message
    assert view.outbound == (
        ResolvedLink(LinkType.UPDATES, target, False, restricted=True),
    )


@pytest.mark.parametrize(
    "visibility",
    [
        Visibility(published=SPACES),
        Visibility(full=frozenset({NS}), published=frozenset({"elsewhere"})),
    ],
    ids=["published-only", "mixed"],
)
def test_unknown_space_needs_full_read_of_every_space(
    visibility: Visibility,
) -> None:
    """Ensure the published level never learns that a space is unknown."""
    new = summary(NEW, links=Links(updates=(AdrId("nowhere", GONE.uuid),)))

    view = resolve([new], NEW, LinkScope(visibility, SPACES))

    assert view.issues == ()


def test_unknown_space_looks_hidden_to_a_reader_of_some() -> None:
    """Ensure a link never tells such a reader which spaces exist."""
    unknown = AdrId("nowhere", GONE.uuid)
    new = summary(NEW, links=Links(updates=(unknown, OLD_ELSEWHERE)))
    index = RelationshipIndex([summary(OLD_ELSEWHERE), new], ())

    view = index.view(NEW, READER_OF_NS)

    assert view.outbound == (
        ResolvedLink(LinkType.UPDATES, unknown, False, restricted=True),
        ResolvedLink(LinkType.UPDATES, OLD_ELSEWHERE, False, restricted=True),
    )
    assert view.issues == ()


@pytest.mark.parametrize("link", ["updates", "obsoletes"])
def test_links_from_another_space_do_not_change_the_status(link: str) -> None:
    """Ensure nobody outside a space marks its records, with a visible link."""
    there = summary(OLD_ELSEWHERE, links=Links(**{link: (OLD,)}))

    view = resolve([summary(OLD), there], OLD, READS_EVERYTHING)

    assert [entry.source for entry in view.inbound] == [OLD_ELSEWHERE]
    assert view.status is DisplayStatus.ACTIVE


def test_hidden_link_is_restricted_and_has_no_effect() -> None:
    """Ensure a link redacted by the store shows as a placeholder only."""
    hidden = HiddenLink(InboundType.OBSOLETED_BY, "elsewhere", OLD, False)
    index = RelationshipIndex([summary(OLD)], [hidden])

    view = index.view(OLD, READER_OF_NS)

    assert (view.inbound, view.restricted_inbound) == ((), (hidden,))
    assert view.status is DisplayStatus.ACTIVE


def test_dormant_hidden_link_is_not_listed() -> None:
    """Ensure a draft's link from a hidden space leaves no trace."""
    hidden = HiddenLink(InboundType.OBSOLETED_BY, "elsewhere", OLD, True)
    index = RelationshipIndex([summary(OLD)], [hidden])

    view = index.view(OLD, READER_OF_NS)

    assert view.restricted_inbound == ()
    assert view.status is DisplayStatus.ACTIVE


def test_hidden_link_only_affects_its_target() -> None:
    """Ensure a hidden link leaves the other records of the index alone."""
    hidden = HiddenLink(InboundType.OBSOLETED_BY, "elsewhere", OLD, False)
    index = RelationshipIndex([summary(OLD), summary(NEW)], [hidden])

    view = index.view(NEW, READER_OF_NS)

    assert view.restricted_inbound == ()
    assert view.status is DisplayStatus.ACTIVE


def test_only_a_reader_of_the_record_learns_its_linkers_spaces() -> None:
    """Ensure the published level of a record names no linker space."""
    published = LinkScope(Visibility(published=frozenset({NS})), SPACES)

    named = (READER_OF_NS.names_linkers(NS), published.names_linkers(NS))

    assert named == (True, False)


@pytest.mark.parametrize(
    "scope", [READER_OF_NS, READS_EVERYTHING], ids=["reader", "everything"]
)
def test_hidden_link_from_an_unconfigured_space_is_ignored(
    scope: LinkScope,
) -> None:
    """Ensure a space no longer configured affects no reader's view."""
    hidden = HiddenLink(InboundType.OBSOLETED_BY, "nowhere", OLD, False)
    index = RelationshipIndex([summary(OLD)], [hidden])

    view = index.view(OLD, scope)

    assert (view.restricted_inbound, view.status) == ((), DisplayStatus.ACTIVE)


@pytest.mark.parametrize(
    ("authored", "inbound"),
    [
        (LinkType.UPDATES, InboundType.UPDATED_BY),
        (LinkType.OBSOLETES, InboundType.OBSOLETED_BY),
    ],
)
def test_hidden_link_of_names_the_authored_link_as_inbound(
    authored: LinkType, inbound: InboundType
) -> None:
    """Ensure the authored link type maps to the target's inbound name."""
    link = HiddenLink.of(authored, "elsewhere", OLD, True)

    assert link == HiddenLink(inbound, "elsewhere", OLD, True)
