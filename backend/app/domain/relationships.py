"""
Relationship resolution across a set of record summaries.

Every summary, link target and inbound link is keyed by
:class:`~app.domain.identity.AdrId`, the namespace and UUID of an ADR.
A link from record *S* to target *T* resolves when the set holds a
summary for *T*; an unknown target yields ``missing_target``. A record
never resolves a link to itself. The same UUID in another namespace is
another ADR, so a link never resolves across namespaces by accident.

The caller passes one summary per ADR: normally its published row,
and, for the record being viewed, the row actually shown (which may be
one of its candidates).

From the resolved links the index derives, for one record:

- inbound links: ``updated_by`` / ``obsoleted_by``;
- errata: erratum records whose ``corrects`` link (authored as
  ``erratum-for``) targets the record;
- display status: ``obsoleted`` if anything obsoletes it, else
  ``updated`` if anything updates it, else ``active``.

**Drafts.** The ``updates``/``obsoletes`` links of a draft are
*dormant*: they are listed (marked :attr:`InboundLink.dormant`) but
leave the target's display status unchanged until the flag is removed.

**Readers.** Every view is for one reader, described by their
:class:`LinkScope`:

- an outbound link into a namespace the reader cannot read
  (:meth:`~app.domain.visibility.Visibility.can_read`) is *restricted*
  (:attr:`ResolvedLink.restricted`), whether that namespace is
  configured or not: it is never resolved and never reported missing,
  so the view reveals nothing about the target, not even whether it
  or its namespace exists;
- an outbound link into a namespace that is not configured yields
  ``unknown_namespace`` instead of ``missing_target``, but only for a
  reader of every configured namespace, who knows their ids anyway;
- an ``updates``/``obsoletes`` link from a linker the reader cannot
  read arrives already redacted by the store, which alone decides
  which linkers those are, as a :class:`HiddenLink`. It has no
  identity of the linker and the index keeps it apart from the
  summaries, so no outbound link ever resolves to it. It still changes
  the display status and is listed as a restricted inbound link
  (:attr:`RelationshipView.restricted_inbound`); a dormant one has no
  effect and is not listed at all, so a placeholder never reveals a
  draft;
- a hidden link from a namespace that is no longer configured has no
  effect for any reader (:meth:`LinkScope.admits`): such rows stay in
  the database but are invisible to everyone.

Public API: :class:`DisplayStatus`, :class:`InboundType`,
:class:`LinkScope`, :class:`RecordSummary`, :class:`HiddenLink`,
:class:`ResolvedLink`, :class:`InboundLink`, :class:`RelationshipView`,
:class:`RelationshipIndex`, :func:`resolve_relationships`.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from app.domain.identity import AdrId
from app.domain.issues import Issue, IssueCode, warning
from app.domain.values import Links, LinkType, RecordKind
from app.domain.visibility import Visibility


class DisplayStatus(StrEnum):
    """Display status derived from inbound lifecycle links."""

    ACTIVE = "active"
    UPDATED = "updated"
    OBSOLETED = "obsoleted"


class InboundType(StrEnum):
    """Reverse names of the ``updates`` / ``obsoletes`` links."""

    UPDATED_BY = "updated_by"
    OBSOLETED_BY = "obsoleted_by"


_INBOUND = {
    LinkType.UPDATES: InboundType.UPDATED_BY,
    LinkType.OBSOLETES: InboundType.OBSOLETED_BY,
}


@dataclass(frozen=True, slots=True)
class LinkScope:
    """
    What one reader may learn about the ADRs linked to and from a record.

    The only place that decides, per namespace, what a link shows (see
    the module docstring): :meth:`restricts`, :meth:`reports_unknown`
    and :meth:`admits`.

    :param visibility: What the reader may see.
    :param configured: Ids of the configured namespaces.
    """

    visibility: Visibility
    configured: frozenset[str]

    def restricts(self, namespace: str) -> bool:
        """
        Tell whether links into a namespace are restricted placeholders.

        Configured or not makes no difference, so a link never tells a
        reader which namespace ids exist.

        :param namespace: Namespace of a link target.
        :returns: ``True`` for a namespace the reader cannot read.
        """
        return not self.visibility.can_read(namespace)

    def reports_unknown(self, namespace: str) -> bool:
        """
        Tell whether a link into a namespace is ``unknown_namespace``.

        :param namespace: Namespace of a link target.
        :returns: ``True`` if it is not configured and the reader can
            read every configured namespace.
        """
        if namespace in self.configured:
            return False
        return all(self.visibility.can_read(known) for known in self.configured)

    def admits(self, link: HiddenLink) -> bool:
        """
        Tell whether a link from a hidden linker may affect the view.

        Rows of a namespace that is no longer configured are invisible
        to everyone, so their links neither change the display status
        nor show as placeholders.

        :param link: A link from an ADR the reader cannot read.
        :returns: ``True`` if the linker's namespace is configured.
        """
        return link.namespace in self.configured


@dataclass(frozen=True, slots=True)
class RecordSummary:
    """
    The relationship-relevant facts about one ADR.

    :param adr_id: The ADR's identity.
    :param links: Validated outbound links of the shown content.
    :param record_kind: Decision or erratum.
    :param draft: Whether the shown content is a draft.
    """

    adr_id: AdrId
    links: Links = Links()
    record_kind: RecordKind = RecordKind.DECISION
    draft: bool = False


@dataclass(frozen=True, slots=True)
class HiddenLink:
    """
    An ``updates``/``obsoletes`` link from an ADR the reader cannot read.

    All the store lets out of such a linker (see
    :meth:`app.storage.port.CatalogStore.list_relationship_candidates`).
    It carries no identity of the linker, so it is never a link target.

    :param link_type: ``updated_by`` or ``obsoleted_by``, as the target
        lists it.
    :param namespace: Namespace of the linking ADR.
    :param target: The linked ADR.
    :param dormant: Whether the linking ADR is a draft, so the link has
        no effect and is not listed.
    """

    link_type: InboundType
    namespace: str
    target: AdrId
    dormant: bool = False

    @classmethod
    def of(
        cls,
        link_type: LinkType,
        namespace: str,
        target: AdrId,
        dormant: bool = False,
    ) -> HiddenLink:
        """
        Build the hidden link of an authored ``updates``/``obsoletes``.

        :param link_type: The relationship as the hidden ADR authored
            it: ``updates`` or ``obsoletes``.
        :param namespace: Namespace of the linking ADR.
        :param target: The linked ADR.
        :param dormant: Whether the linking ADR is a draft.
        :returns: The link, named as the target lists it.
        :raises KeyError: For any other link type.
        """
        return cls(_INBOUND[link_type], namespace, target, dormant)


@dataclass(frozen=True, slots=True)
class ResolvedLink:
    """
    One outbound link and whether it resolved.

    :param link_type: The authored relationship.
    :param target: The authored target.
    :param resolved: Whether the target is in the catalog; always
        ``False`` for a restricted link.
    :param restricted: Whether the target's namespace is one the reader
        cannot read (a placeholder).
    """

    link_type: LinkType
    target: AdrId
    resolved: bool
    restricted: bool = False


@dataclass(frozen=True, slots=True)
class InboundLink:
    """
    A link from another record, which the reader can read, to this one.

    :param link_type: ``updated_by`` or ``obsoleted_by``.
    :param source: Identity of the linking record.
    :param dormant: Whether the linking record is a draft, so the link
        has no effect yet.
    """

    link_type: InboundType
    source: AdrId
    dormant: bool = False


@dataclass(frozen=True, slots=True)
class RelationshipView:
    """
    All relationship facts for one record.

    :param adr_id: Identity of the record.
    :param outbound: Resolved outbound links in authored order.
    :param inbound: Inbound ``updated_by`` / ``obsoleted_by`` links
        from records the reader can read.
    :param restricted_inbound: Inbound links from records the reader
        cannot read, none dormant: placeholders that may only show the
        link type and the linker's namespace.
    :param errata: Identities of errata correcting this record.
    :param status: Derived display status.
    :param issues: ``missing_target`` and ``unknown_namespace`` issues
        for this record.
    """

    adr_id: AdrId
    outbound: tuple[ResolvedLink, ...]
    inbound: tuple[InboundLink, ...]
    restricted_inbound: tuple[HiddenLink, ...]
    errata: tuple[AdrId, ...]
    status: DisplayStatus
    issues: tuple[Issue, ...]

    def inbound_ids(self, link_type: InboundType) -> tuple[AdrId, ...]:
        """
        List the linking records of inbound links of one type.

        :param link_type: The inbound type to select.
        :returns: Source identities, e.g. the records obsoleting this one.
        """
        return tuple(
            link.source for link in self.inbound if link.link_type is link_type
        )

    def first_link(self, link_type: LinkType) -> ResolvedLink | None:
        """
        Find the first outbound link of one type (e.g. ``corrects``).

        :param link_type: The relationship to select.
        :returns: The link, or ``None`` if the record has none.
        """
        return next(
            (link for link in self.outbound if link.link_type is link_type),
            None,
        )


def _scoped(link: ResolvedLink, scope: LinkScope) -> ResolvedLink:
    """
    Turn a link the reader may not follow into a placeholder.

    :param link: The resolved link.
    :param scope: The reader's scope.
    :returns: *link*, or an unresolved restricted copy of it.
    """
    if not scope.restricts(link.target.namespace):
        return link
    return ResolvedLink(link.link_type, link.target, False, restricted=True)


def _link_issue(
    link: ResolvedLink, namespace: str, scope: LinkScope
) -> Issue | None:
    """
    Describe an unresolved outbound link.

    :param link: The resolved link.
    :param namespace: Namespace of the linking record; a target in it
        is named by its UUID alone, as it is authored.
    :param scope: The reader's scope.
    :returns: A warning, or ``None`` if the link resolved, or is
        restricted and not reported as ``unknown_namespace``.
    """
    if link.resolved:
        return None
    target = link.target
    if scope.reports_unknown(target.namespace):
        return warning(
            IssueCode.UNKNOWN_NAMESPACE,
            f"`{link.link_type.value}` target {target} is in the unknown "
            f"namespace `{target.namespace}`; check the namespace id",
        )
    if link.restricted:
        return None
    shown = target.uuid if target.namespace == namespace else target
    return warning(
        IssueCode.MISSING_TARGET,
        f"`{link.link_type.value}` target {shown} was not found in the catalog",
    )


class RelationshipIndex:
    """
    Pre-computed relationships for a set of record summaries.

    Build it once per set of summaries, then call :meth:`view` per
    record. The index is not modified after construction.
    """

    def __init__(
        self,
        summaries: Iterable[RecordSummary],
        hidden_links: Iterable[HiddenLink],
    ) -> None:
        """
        Index summaries and resolve every outbound link once.

        :param summaries: One summary per ADR; links resolve against
            these only.
        :param hidden_links: Links from ADRs the reader cannot read;
            they only add restricted inbound links and change the
            display status.
        :raises ValueError: If two summaries share an identity.
        """
        self._hidden = tuple(hidden_links)
        self._records: dict[AdrId, RecordSummary] = {}
        for summary in summaries:
            if summary.adr_id in self._records:
                raise ValueError(f"duplicate summary for {summary.adr_id}")
            self._records[summary.adr_id] = summary
        self._reverse: dict[AdrId, list[tuple[LinkType, AdrId]]] = defaultdict(
            list
        )
        for summary in self._records.values():
            for link in self._outbound(summary):
                if link.resolved:
                    self._reverse[link.target].append(
                        (link.link_type, summary.adr_id)
                    )

    def _outbound(self, summary: RecordSummary) -> tuple[ResolvedLink, ...]:
        """
        Resolve the outbound links of one record.

        :param summary: The linking record.
        :returns: Its links in authored order.
        """
        return tuple(
            ResolvedLink(
                link_type,
                target,
                target != summary.adr_id and target in self._records,
            )
            for link_type, target in summary.links.pairs()
        )

    def _inbound(self, adr_id: AdrId) -> tuple[InboundLink, ...]:
        """
        List the inbound lifecycle links of one record.

        :param adr_id: Identity of the record.
        :returns: The links from records the reader can read.
        """
        return tuple(
            InboundLink(
                _INBOUND[link_type], source, self._records[source].draft
            )
            for link_type, source in self._reverse.get(adr_id, [])
            if link_type in _INBOUND
        )

    def view(self, adr_id: AdrId, scope: LinkScope) -> RelationshipView:
        """
        Compute the relationship view of one record for one reader.

        :param adr_id: Identity of the record.
        :param scope: What the reader may learn (see the module
            docstring).
        :returns: Outbound, inbound, errata, status and issues.
        :raises KeyError: If *adr_id* is not in the index.
        """
        outbound = tuple(
            _scoped(link, scope)
            for link in self._outbound(self._records[adr_id])
        )
        inbound = self._inbound(adr_id)
        restricted = tuple(
            link
            for link in self._hidden
            if link.target == adr_id and not link.dormant and scope.admits(link)
        )
        errata = tuple(
            source
            for link_type, source in self._reverse.get(adr_id, [])
            if link_type is LinkType.CORRECTS
            and self._records[source].record_kind is RecordKind.ERRATUM
        )
        issues = (
            _link_issue(link, adr_id.namespace, scope) for link in outbound
        )
        return RelationshipView(
            adr_id=adr_id,
            outbound=outbound,
            inbound=inbound,
            restricted_inbound=restricted,
            errata=errata,
            status=_status(inbound, restricted),
            issues=tuple(issue for issue in issues if issue is not None),
        )


def _status(
    inbound: tuple[InboundLink, ...], restricted: tuple[HiddenLink, ...]
) -> DisplayStatus:
    """
    Derive the display status from inbound links that are not dormant.

    :param inbound: Inbound links from records the reader can read.
    :param restricted: Inbound links from records they cannot read.
    :returns: ``obsoleted`` before ``updated`` before ``active``.
    """
    types = {link.link_type for link in inbound if not link.dormant}
    types |= {link.link_type for link in restricted}
    if InboundType.OBSOLETED_BY in types:
        return DisplayStatus.OBSOLETED
    if InboundType.UPDATED_BY in types:
        return DisplayStatus.UPDATED
    return DisplayStatus.ACTIVE


def resolve_relationships(
    summaries: Iterable[RecordSummary], adr_id: AdrId, scope: LinkScope
) -> RelationshipView:
    """
    Compute the relationship view of one record in a single call.

    Use :class:`RelationshipIndex` directly when viewing many records.

    :param summaries: All summaries to resolve against.
    :param adr_id: Identity of the record of interest.
    :param scope: What the reader may learn; see
        :meth:`RelationshipIndex.view`.
    :returns: The relationship view.
    :raises KeyError: If *adr_id* is not among *summaries*.
    """
    return RelationshipIndex(summaries, ()).view(adr_id, scope)
