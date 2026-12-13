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

**Readers.** A view for a reader takes their :class:`LinkScope`:

- an outbound link into a namespace that is not configured stays
  unresolved and yields ``unknown_namespace`` instead of
  ``missing_target``;
- an outbound link into a configured namespace the reader cannot read
  is *restricted* (:attr:`ResolvedLink.restricted`): it is never
  resolved and never reported missing, so the view reveals nothing
  about the target, not even whether it exists;
- a linker the reader cannot read (a :attr:`RecordSummary.restricted`
  summary, or any summary outside the readable namespaces) still
  changes the display status, and is listed as a restricted inbound
  link (:attr:`InboundLink.restricted`); a restricted linker whose link
  is dormant has no effect and is not listed at all, so a placeholder
  never reveals a draft.

Without a scope every namespace counts as configured and readable;
that is only right for summaries the caller may see in full.

Public API: :class:`DisplayStatus`, :class:`InboundType`,
:class:`LinkScope`, :class:`RecordSummary`, :class:`ResolvedLink`,
:class:`InboundLink`, :class:`RelationshipView`,
:class:`RelationshipIndex`, :func:`resolve_relationships`.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from app.domain.identity import AdrId
from app.domain.issues import Issue, IssueCode, warning
from app.domain.values import Links, LinkType, RecordKind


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
    What one reader may learn about the ADRs a record is linked with.

    :param readable: Namespaces the reader can read.
    :param configured: Namespaces of the configuration.
    """

    readable: frozenset[str]
    configured: frozenset[str]

    def restricts(self, namespace: str) -> bool:
        """
        Tell whether links into a namespace are restricted placeholders.

        :param namespace: Namespace of a link target.
        :returns: ``True`` for a configured namespace the reader cannot
            read.
        """
        return namespace in self.configured and namespace not in self.readable


@dataclass(frozen=True, slots=True)
class RecordSummary:
    """
    The relationship-relevant facts about one ADR.

    :param adr_id: The ADR's identity. For a restricted summary only
        its namespace is real: the UUID is a stand-in key.
    :param links: Validated outbound links of the shown content; of a
        restricted summary only its ``updates``/``obsoletes`` links to
        the viewed record.
    :param record_kind: Decision or erratum.
    :param draft: Whether the shown content is a draft.
    :param restricted: Whether this is a redacted linker of a namespace
        the reader cannot read (see
        :meth:`app.storage.port.CatalogStore.list_relationship_candidates`).
    """

    adr_id: AdrId
    links: Links = Links()
    record_kind: RecordKind = RecordKind.DECISION
    draft: bool = False
    restricted: bool = False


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
    A link from another record to this one.

    :param link_type: ``updated_by`` or ``obsoleted_by``.
    :param source: Identity of the linking record; of a restricted link
        only the namespace may be shown.
    :param dormant: Whether the linking record is a draft, so the link
        has no effect yet (never for a restricted link).
    :param restricted: Whether the reader cannot read the linking
        record (a placeholder).
    """

    link_type: InboundType
    source: AdrId
    dormant: bool = False
    restricted: bool = False


@dataclass(frozen=True, slots=True)
class RelationshipView:
    """
    All relationship facts for one record.

    :param adr_id: Identity of the record.
    :param outbound: Resolved outbound links in authored order.
    :param inbound: Inbound ``updated_by`` / ``obsoleted_by`` links.
    :param errata: Identities of errata correcting this record.
    :param status: Derived display status.
    :param issues: ``missing_target`` and ``unknown_namespace`` issues
        for this record.
    """

    adr_id: AdrId
    outbound: tuple[ResolvedLink, ...]
    inbound: tuple[InboundLink, ...]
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


def _scoped(link: ResolvedLink, scope: LinkScope | None) -> ResolvedLink:
    """
    Turn a link the reader may not follow into a placeholder.

    :param link: The resolved link.
    :param scope: The reader's scope, or ``None``.
    :returns: *link*, or an unresolved restricted copy of it.
    """
    if scope is None or not scope.restricts(link.target.namespace):
        return link
    return ResolvedLink(link.link_type, link.target, False, restricted=True)


def _link_issue(
    link: ResolvedLink, namespace: str, scope: LinkScope | None
) -> Issue | None:
    """
    Describe an unresolved outbound link.

    :param link: The resolved link.
    :param namespace: Namespace of the linking record; a target in it
        is named by its UUID alone, as it is authored.
    :param scope: The reader's scope, or ``None``.
    :returns: A warning, or ``None`` if the link resolved or is
        restricted.
    """
    if link.resolved or link.restricted:
        return None
    target = link.target
    if scope is not None and target.namespace not in scope.configured:
        return warning(
            IssueCode.UNKNOWN_NAMESPACE,
            f"`{link.link_type.value}` target {target} is in the unknown "
            f"namespace `{target.namespace}`; check the namespace id",
        )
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

    def __init__(self, summaries: Iterable[RecordSummary]) -> None:
        """
        Index summaries and resolve every outbound link once.

        :param summaries: One summary per ADR.
        :raises ValueError: If two summaries share an identity.
        """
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

    def _inbound(
        self, adr_id: AdrId, scope: LinkScope | None
    ) -> tuple[InboundLink, ...]:
        """
        List the inbound lifecycle links of one record.

        :param adr_id: Identity of the record.
        :param scope: The reader's scope, or ``None``.
        :returns: The links; a dormant link of a restricted linker is
            left out.
        """
        result: list[InboundLink] = []
        for link_type, source in self._reverse.get(adr_id, []):
            linker = self._records[source]
            restricted = linker.restricted or (
                scope is not None and source.namespace not in scope.readable
            )
            if link_type in _INBOUND and not (restricted and linker.draft):
                result.append(
                    InboundLink(
                        _INBOUND[link_type], source, linker.draft, restricted
                    )
                )
        return tuple(result)

    def view(
        self, adr_id: AdrId, scope: LinkScope | None = None
    ) -> RelationshipView:
        """
        Compute the relationship view of one record.

        :param adr_id: Identity of the record.
        :param scope: What the reader may learn (see the module
            docstring); ``None`` treats every namespace as configured
            and readable.
        :returns: Outbound, inbound, errata, status and issues.
        :raises KeyError: If *adr_id* is not in the index.
        """
        outbound = tuple(
            _scoped(link, scope)
            for link in self._outbound(self._records[adr_id])
        )
        inbound = self._inbound(adr_id, scope)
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
            errata=errata,
            status=_status(inbound),
            issues=tuple(issue for issue in issues if issue is not None),
        )


def _status(inbound: tuple[InboundLink, ...]) -> DisplayStatus:
    """
    Derive the display status from inbound links that are not dormant.

    :param inbound: Inbound links of the record.
    :returns: ``obsoleted`` before ``updated`` before ``active``.
    """
    types = {link.link_type for link in inbound if not link.dormant}
    if InboundType.OBSOLETED_BY in types:
        return DisplayStatus.OBSOLETED
    if InboundType.UPDATED_BY in types:
        return DisplayStatus.UPDATED
    return DisplayStatus.ACTIVE


def resolve_relationships(
    summaries: Iterable[RecordSummary],
    adr_id: AdrId,
    scope: LinkScope | None = None,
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
    return RelationshipIndex(summaries).view(adr_id, scope)
