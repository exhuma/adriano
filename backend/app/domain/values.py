"""
Value types shared by record parsing, relationships and storage.

Public API: :class:`RecordKind`, :class:`TitleSource`, :class:`LinkType`,
:class:`Links` (``to_dict`` / ``from_dict`` for the stored JSON shape).
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import cast

from app.domain.identity import AdrId


class RecordKind(StrEnum):
    """Kind of ADR record."""

    DECISION = "decision"
    ERRATUM = "erratum"


class TitleSource(StrEnum):
    """Where the display title came from."""

    FRONTMATTER = "frontmatter"
    H1 = "h1"
    FILENAME = "filename"


class LinkType(StrEnum):
    """Outbound relationship types, named as written in frontmatter."""

    UPDATES = "updates"
    OBSOLETES = "obsoletes"
    CORRECTS = "corrects"


@dataclass(frozen=True, slots=True)
class Links:
    """
    Outbound relationships of one record, by target identity.

    Targets are :class:`~app.domain.identity.AdrId` values: a link
    authored as a bare UUID targets the linking record's own namespace.

    :param updates: Earlier decisions this record updates.
    :param obsoletes: Decisions this record replaces (includes the
        legacy ``deprecates`` value).
    :param corrects: The decision this erratum corrects, if any.
    """

    updates: tuple[AdrId, ...] = ()
    obsoletes: tuple[AdrId, ...] = ()
    corrects: AdrId | None = None

    def pairs(self) -> tuple[tuple[LinkType, AdrId], ...]:
        """
        List every outbound link with its type, in a stable order.

        :returns: ``(link type, target)`` pairs.
        """
        result = [(LinkType.UPDATES, target) for target in self.updates]
        result += [(LinkType.OBSOLETES, target) for target in self.obsoletes]
        if self.corrects is not None:
            result.append((LinkType.CORRECTS, self.corrects))
        return tuple(result)

    def to_dict(self) -> dict[str, list[str] | str | None]:
        """
        Convert to the JSON-serialisable shape stored in ``record.links``.

        :returns: ``{"updates": [...], "obsoletes": [...],
            "corrects": target-or-None}`` with every target qualified as
            ``<namespace>:<uuid>``.
        """
        return {
            "updates": [str(target) for target in self.updates],
            "obsoletes": [str(target) for target in self.obsoletes],
            "corrects": None if self.corrects is None else str(self.corrects),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object], *, namespace: str) -> Links:
        """
        Rebuild links from :meth:`to_dict` output.

        :param data: Stored mapping; missing keys mean no links.
        :param namespace: Namespace of the linking record, for a target
            stored without one.
        :returns: The links.
        :raises ValueError: If a stored target is malformed.
        """
        updates = cast(Iterable[object], data.get("updates") or [])
        obsoletes = cast(Iterable[object], data.get("obsoletes") or [])
        corrects = data.get("corrects")

        def parse(item: object) -> AdrId:
            return AdrId.parse(str(item), namespace=namespace)

        return cls(
            updates=tuple(parse(item) for item in updates),
            obsoletes=tuple(parse(item) for item in obsoletes),
            corrects=None if corrects is None else parse(corrects),
        )
