"""
Relationship part of the record detail page (read-only).

Builds a :class:`~app.domain.relationships.RelationshipIndex` for one
detail request and converts the record's view into API-ready values
(outbound/inbound links and errata with titles, display status and
read-time relationship issues).

Design decisions worth recording:

- **Links resolve by ADR.** A namespace and UUID identify one ADR
  across every registration and project of the namespace, so a link
  target is either in the catalog or missing; there are no resolution
  tiers and no ambiguity. A bare UUID in the frontmatter names an ADR
  of the linking record's own namespace, ``<namespace>:<uuid>`` one of
  any namespace (stored qualified either way). Targets
  and inbound links are **published** ADRs; the viewed record takes
  part with the row actually shown (published or candidate), so a
  candidate's outbound links resolve against published ADRs.
  Candidates of *other* ADRs are not link targets.
- **Cost of the detail endpoint.** :meth:`~app.storage.port.
  CatalogStore.list_relationship_candidates` fetches only the
  published rows that can affect the viewed record (its own link
  targets and the rows linking back to it), not every published row
  (see ``docs/developer/performance.rst``). Titles of related records
  come from one more query (:meth:`~app.storage.port.CatalogStore.
  published_titles`).
- **Which errata belong to a record.** Errata are fetched by the
  record's ADR (:meth:`~app.storage.port.CatalogStore.
  list_errata_for`, published *and* candidate rows from every
  registration of its namespace): every erratum whose ``erratum-for``
  is the ADR belongs to it, on its published row and on its candidates
  alike. An erratum row of the ADR itself (``erratum-for`` its own
  UUID) is not listed.
- **The erratum's own target.** On an erratum's page the ``corrects``
  link is reported as :class:`ErratumForInfo` and dropped from the
  outbound links.
- **Errata of errata.** An erratum never lists errata of its own (its
  page has no Errata section and a zero summary): errata correct
  decisions. An erratum whose ``erratum-for`` is another erratum keeps
  ``erratum_for.resolved`` but gets the read-time warning
  ``erratum_target_is_erratum``.
- **Links across namespaces.** Related rows, errata and titles are
  read with the caller's visibility; errata stay in the record's
  namespace, which the caller can read. A link into another namespace
  is resolved per reader (:class:`~app.domain.relationships.LinkScope`,
  from the visibility and the configured namespace ids passed in):
  into a namespace the caller cannot read, configured or not, it is a
  restricted placeholder with the link type and the authored target
  (namespace and UUID, which the viewed document already shows), and
  no title, resolution or ``missing_target`` issue. A link into a
  namespace that is not configured gets the ``unknown_namespace``
  issue only for a caller who reads every configured namespace fully;
  anyone else could learn from it which namespace ids exist.
- **Hidden linkers.** An ``updates``/``obsoletes`` link from a
  namespace the caller cannot read still changes the display status
  (ADR 0027). The store returns such links redacted and apart from the
  summaries (:class:`~app.domain.relationships.HiddenLink`), without
  any identity of the linker, so no outbound link can resolve to one.
  They are listed as restricted inbound links with only the link type
  and the namespace (no UUID, title or draft flag), and a dormant one
  is not listed. Links from a namespace that is no longer configured
  have no effect at all: its rows are invisible to everyone.
- **No namespace at the published level.** A caller who sees the
  viewed record's namespace only at the published level gets these
  placeholders without the namespace, ordered by link type alone, so
  neither their content nor their order names a namespace the caller
  cannot read (ADR 0028). The namespace is dropped here, not in SQL
  like the linker's other columns: the store does not know the
  configuration, and :meth:`~app.domain.relationships.LinkScope.admits`
  needs the namespace to drop the linkers of namespaces that are no
  longer configured. It never leaves this module.

Public API: :class:`OutboundLinkInfo`, :class:`InboundLinkInfo`,
:class:`ErratumForInfo`, :class:`RecordRelationships`,
:func:`build_relationships`.
"""

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from app.domain.identity import AdrId
from app.domain.issues import Issue, IssueCode, warning
from app.domain.relationships import (
    DisplayStatus,
    HiddenLink,
    InboundLink,
    InboundType,
    LinkScope,
    RecordSummary,
    RelationshipIndex,
    RelationshipView,
    ResolvedLink,
)
from app.domain.values import LinkType, RecordKind
from app.domain.visibility import Visibility
from app.storage.port import CatalogStore, ErratumRow, StoredRecord

__all__ = [
    "ErratumForInfo",
    "InboundLinkInfo",
    "OutboundLinkInfo",
    "RecordRelationships",
    "build_relationships",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class OutboundLinkInfo:
    """
    One outbound link and whether it resolved.

    :param link_type: The authored relationship.
    :param target_namespace: Namespace of the target.
    :param target_uuid: The authored target UUID; with the namespace it
        addresses the target's published row
        (``/ns/{namespace}/records/{uuid}``).
    :param resolved: Whether the target is in the catalog; always
        ``False`` when :attr:`restricted`.
    :param target_title: Resolved target title, or ``None`` (always
        when :attr:`restricted`).
    :param restricted: Whether the caller cannot read the target's
        namespace: a placeholder that only names the namespace and the
        authored UUID.
    """

    link_type: LinkType
    target_namespace: str
    target_uuid: uuid.UUID
    resolved: bool
    target_title: str | None
    restricted: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class InboundLinkInfo:
    """
    A link from another record to the one being viewed.

    :param link_type: ``updated_by`` or ``obsoleted_by``.
    :param source_namespace: Namespace of the linking record; ``None``
        when :attr:`restricted` and the caller sees the viewed record's
        namespace only at the published level.
    :param source_uuid: UUID of the linking record (a published ADR);
        ``None`` when :attr:`restricted`.
    :param source_title: Title of the linking record; ``None`` when
        :attr:`restricted`.
    :param draft: Whether the linking record is a draft: the link has no
        effect on the status yet (never for a restricted link).
    :param restricted: Whether the caller cannot read the linking
        record: a placeholder that only names the link type and, to a
        reader of the viewed record's namespace, the namespace.
    """

    link_type: InboundType
    source_namespace: str | None
    source_uuid: uuid.UUID | None
    source_title: str | None
    draft: bool
    restricted: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ErratumForInfo:
    """
    The decision an erratum corrects (its ``erratum-for``).

    :param namespace: Namespace of the target (the erratum's own).
    :param uuid: The authored target UUID.
    :param title: Resolved target title, or ``None``.
    :param resolved: Whether the target is in the catalog.
    """

    namespace: str
    uuid: uuid.UUID
    title: str | None
    resolved: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordRelationships:
    """
    Relationship facts of one record, ready for the detail page.

    :param outbound_links: Resolved outbound links, authored order;
        without an erratum's own ``corrects`` link.
    :param inbound_links: Inbound ``updated_by``/``obsoleted_by`` links.
    :param errata: Erratum rows (published first, then candidates)
        that belong to the record; see the module docstring.
    :param erratum_for: For an erratum, the decision it corrects.
    :param status: Derived display status.
    :param issues: Read-time relationship issues (``missing_target``,
        ``unknown_namespace``, ``erratum_target_is_erratum``).
    """

    outbound_links: tuple[OutboundLinkInfo, ...]
    inbound_links: tuple[InboundLinkInfo, ...]
    errata: tuple[ErratumRow, ...]
    erratum_for: ErratumForInfo | None
    status: DisplayStatus
    issues: tuple[Issue, ...]


def _summaries(
    store: CatalogStore, record: StoredRecord, visibility: Visibility
) -> tuple[dict[AdrId, RecordSummary], list[HiddenLink]]:
    """
    Collect the input of the relationship index for one request.

    :param store: Store of the caller's unit of work.
    :param record: The row whose detail page is being assembled.
    :param visibility: What the caller may see.
    :returns: Summaries by ADR: the related visible published ADRs plus
        the viewed row for its own ADR; and the links to the record
        from ADRs the caller cannot read.
    """
    targets = [target for _link_type, target in record.links.pairs()]
    related, hidden = store.list_relationship_candidates(
        record.id, targets, visibility=visibility
    )
    summaries = {summary.adr_id: summary for summary in related}
    summaries[record.id] = RecordSummary(
        adr_id=record.id,
        links=record.links,
        record_kind=record.record_kind,
        draft=record.draft,
    )
    return summaries, hidden


def _errata(
    store: CatalogStore, record: StoredRecord, visibility: Visibility
) -> tuple[ErratumRow, ...]:
    """
    List the errata of the record (see the module docstring).

    :param store: Store of the caller's unit of work.
    :param record: The viewed record.
    :param visibility: What the caller may see.
    :returns: The visible erratum rows, in store order.
    """
    if record.record_kind is RecordKind.ERRATUM:
        return ()
    rows = store.list_errata_for(record.id, visibility=visibility)
    return tuple(row for row in rows if row.id != record.id)


def _erratum_target_issues(
    erratum_for: ErratumForInfo | None,
    summaries: dict[AdrId, RecordSummary],
) -> tuple[Issue, ...]:
    """
    Flag an erratum whose ``erratum-for`` resolved to another erratum.

    The domain cannot see this at validation time (it needs the
    target's kind), so it is a read-time issue like ``missing_target``.

    :param erratum_for: The viewed erratum's target, if any.
    :param summaries: The record's relationship summaries.
    :returns: One warning, or nothing.
    """
    if erratum_for is None or not erratum_for.resolved:
        return ()
    target = summaries.get(AdrId(erratum_for.namespace, erratum_for.uuid))
    if target is None or target.record_kind is not RecordKind.ERRATUM:
        return ()
    return (
        warning(
            IssueCode.ERRATUM_TARGET_IS_ERRATUM,
            f"`erratum-for` {erratum_for.uuid} is another erratum; an "
            "erratum should correct a decision, so point it at the "
            "decision the corrected erratum is for",
        ),
    )


def _related_titles(
    store: CatalogStore, view: RelationshipView, visibility: Visibility
) -> dict[AdrId, str]:
    """
    Look up the title of every record referenced by a relationship view.

    :param store: Store of the caller's unit of work.
    :param view: The relationship view.
    :param visibility: What the caller may see.
    :returns: Title by ADR, for ADRs with a visible published row;
        restricted links are not looked up.
    """
    ids = {link.target for link in view.outbound if link.resolved}
    ids |= {link.source for link in view.inbound}
    return store.published_titles(ids, visibility=visibility)


def _outbound_links(
    links: Iterable[ResolvedLink], titles: dict[AdrId, str]
) -> tuple[OutboundLinkInfo, ...]:
    """Convert resolved outbound links to :class:`OutboundLinkInfo`."""
    return tuple(
        OutboundLinkInfo(
            link_type=link.link_type,
            target_namespace=link.target.namespace,
            target_uuid=link.target.uuid,
            resolved=link.resolved,
            target_title=titles.get(link.target) if link.resolved else None,
            restricted=link.restricted,
        )
        for link in links
    )


def _inbound_link(
    link: InboundLink, titles: dict[AdrId, str]
) -> InboundLinkInfo:
    """
    Convert one inbound link to :class:`InboundLinkInfo`.

    :param link: The inbound link from a record the caller can read.
    :param titles: Titles of the visible linking records.
    :returns: The link.
    """
    return InboundLinkInfo(
        link_type=link.link_type,
        source_namespace=link.source.namespace,
        source_uuid=link.source.uuid,
        source_title=titles.get(link.source, ""),
        draft=link.dormant,
        restricted=False,
    )


def _restricted_inbound_links(
    links: Iterable[HiddenLink], named: bool
) -> tuple[InboundLinkInfo, ...]:
    """
    Convert the inbound links from hidden linkers to placeholders.

    :param links: The links of records the caller cannot read, in store
        order (by namespace).
    :param named: Whether the caller may learn the linkers' namespaces
        (:meth:`~app.domain.relationships.LinkScope.names_linkers`).
    :returns: The links with only their type and, if *named*, the
        linker's namespace; otherwise ordered by type alone (module
        docstring).
    """
    if not named:
        links = sorted(links, key=lambda link: link.link_type)
    return tuple(
        InboundLinkInfo(
            link_type=link.link_type,
            source_namespace=link.namespace if named else None,
            source_uuid=None,
            source_title=None,
            draft=False,
            restricted=True,
        )
        for link in links
    )


def _erratum_for(
    record: StoredRecord, links: Iterable[OutboundLinkInfo]
) -> ErratumForInfo | None:
    """
    Report the decision an erratum corrects.

    :param record: The viewed record.
    :param links: Its resolved outbound links.
    :returns: The target, or ``None`` for a decision or an erratum
        without a valid ``erratum-for``.
    """
    if record.record_kind is not RecordKind.ERRATUM:
        return None
    for link in links:
        if link.link_type is LinkType.CORRECTS:
            return ErratumForInfo(
                namespace=link.target_namespace,
                uuid=link.target_uuid,
                title=link.target_title,
                resolved=link.resolved,
            )
    return None


def build_relationships(
    store: CatalogStore,
    record: StoredRecord,
    *,
    visibility: Visibility,
    namespaces: Collection[str],
) -> RecordRelationships:
    """
    Resolve the relationships of one record for its detail page.

    :param store: Store of the caller's unit of work.
    :param record: The viewed row (published or candidate).
    :param visibility: What the caller may see; every related row is
        read with it, and links into namespaces it does not show are
        placeholders.
    :param namespaces: Ids of the configured namespaces; a link into
        any other is ``unknown_namespace`` for a full reader of all of
        them.
    :returns: Links, errata, status and read-time issues.
    """
    summaries, hidden = _summaries(store, record, visibility)
    scope = LinkScope(visibility, configured=frozenset(namespaces))
    index = RelationshipIndex(summaries.values(), hidden)
    view = index.view(record.id, scope)
    titles = _related_titles(store, view, visibility)
    outbound = _outbound_links(view.outbound, titles)
    erratum_for = _erratum_for(record, outbound)
    if erratum_for is not None:
        outbound = tuple(
            link for link in outbound if link.link_type is not LinkType.CORRECTS
        )
    return RecordRelationships(
        outbound_links=outbound,
        inbound_links=(
            *(_inbound_link(link, titles) for link in view.inbound),
            *_restricted_inbound_links(
                view.restricted_inbound, scope.names_linkers(record.namespace)
            ),
        ),
        errata=_errata(store, record, visibility),
        erratum_for=erratum_for,
        status=view.status,
        issues=view.issues + _erratum_target_issues(erratum_for, summaries),
    )
