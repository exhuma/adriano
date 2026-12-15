"""
Shared request parameters of the catalog routes.

**Record addresses.** An ADR is its namespace and UUID, so every route
that addresses one lives under ``/api/v1/ns/{namespace}/records/
{adr_uuid}``. The dependencies here read those path parameters (and
the ref, where the route has one) into a
:class:`~app.services.record_lookup.RecordAddress`. The namespace is
not validated against a pattern or the configuration: an unknown
namespace finds no record and answers exactly like an unknown UUID
(404 ``record_not_found``).

**List queries.** The search and not-indexed list routes take their
filters as query-parameter models (:class:`SearchParams`,
:class:`NotIndexedParams`); FastAPI still publishes every field as its
own query parameter. ``namespace`` is repeatable on both
(``?namespace=a&namespace=b``); omitted, every namespace the caller can
read is listed. The location of one Not indexed entry is a model too
(:class:`NotIndexedLocationParams`).

Public API: :data:`DEFAULT_PAGE_SIZE`, :func:`adr_address`,
:func:`candidate_address`, :func:`ref_address`, :class:`SearchParams`,
:class:`NotIndexedParams`, :class:`NotIndexedLocationParams`,
:func:`namespaces`, :func:`error_responses`, :data:`read_or_operate`.
"""

import uuid
from typing import Annotated, Any

from fastapi import Path, Query
from pydantic import BaseModel, Field

from app.auth.deps import require_any
from app.config_access import Permission
from app.domain.identity import AdrId
from app.domain.issues import IssueCode
from app.services.record_lookup import RecordAddress
from app.services.search import RecordTypeFilter
from app.storage.port import (
    MAX_PAGE_SIZE,
    IntakeKind,
    NotIndexedKey,
    RecordState,
    SearchSort,
)

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "NotIndexedLocationParams",
    "NotIndexedParams",
    "SearchParams",
    "adr_address",
    "candidate_address",
    "namespaces",
    "ref_address",
]

#: Page size of the list routes when none is requested.
DEFAULT_PAGE_SIZE = 20

_REF = (
    "Ref of a candidate; omitted: the published row (or, without one, "
    "the newest candidate)."
)
_NAMESPACES = (
    "Only these namespaces (repeatable); omitted: every namespace the "
    "caller can read."
)

_NamespacePath = Annotated[str, Path(description="Namespace of the ADR.")]
_UuidPath = Annotated[uuid.UUID, Path(description="The ADR's authored UUID.")]


def adr_address(
    namespace: _NamespacePath, adr_uuid: _UuidPath
) -> RecordAddress:
    """
    Address an ADR's default row (published, else newest candidate).

    :param namespace: Namespace path parameter.
    :param adr_uuid: UUID path parameter.
    :returns: The address without a ref.
    """
    return RecordAddress(AdrId(namespace, adr_uuid))


def candidate_address(
    namespace: _NamespacePath,
    adr_uuid: _UuidPath,
    ref: Annotated[
        str, Path(description="The candidate's git ref; may contain /.")
    ],
) -> RecordAddress:
    """
    Address the row of an ADR read from a ref given in the path.

    :param namespace: Namespace path parameter.
    :param adr_uuid: UUID path parameter.
    :param ref: Ref path parameter (the last path segment).
    :returns: The address.
    """
    return RecordAddress(AdrId(namespace, adr_uuid), ref)


def ref_address(
    namespace: _NamespacePath,
    adr_uuid: _UuidPath,
    ref: str | None = Query(default=None, max_length=255, description=_REF),
) -> RecordAddress:
    """
    Address a row of an ADR with an optional ``ref`` query parameter.

    Used by routes whose path cannot end in a ref (diff, decisions).

    :param namespace: Namespace path parameter.
    :param adr_uuid: UUID path parameter.
    :param ref: Optional candidate ref.
    :returns: The address.
    """
    return RecordAddress(AdrId(namespace, adr_uuid), ref)


class SearchParams(BaseModel):
    """Query parameters of ``GET /api/v1/records``."""

    q: str | None = Field(default=None, description="Free text search.")
    namespace: list[str] | None = Field(default=None, description=_NAMESPACES)
    source: str | None = Field(default=None, description="Registration id.")
    project: str | None = Field(default=None, description="Project path.")
    state: RecordState | None = Field(default=None, description="state")
    needs_approval: bool = Field(
        default=False,
        description=(
            "Only records whose current content does not satisfy the "
            "policy: pending, rejected, changed since acceptance, or "
            "policy missing."
        ),
    )
    record_type: RecordTypeFilter = Field(
        default=RecordTypeFilter.DECISION,
        description=(
            "Which records to return: `decision` (default), `erratum`, "
            "or `all`. Combines with every other filter."
        ),
    )
    draft: bool | None = Field(
        default=None,
        description=(
            "`true`: only drafts; `false`: leave drafts out; omitted: "
            "both. Combines with every other filter."
        ),
    )
    sort: SearchSort | None = Field(
        default=None,
        description=(
            "Result order: `relevance` (text rank, best first), `title` "
            "(A-Z) or `recent` (content last changed, newest first). "
            "Default: `relevance` when `q` is set, else `title`; "
            "`relevance` without `q` falls back to `title`. Ties are "
            "broken by title, then namespace, UUID, state and ref."
        ),
    )
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)


class NotIndexedParams(BaseModel):
    """Query parameters of ``GET /api/v1/not-indexed``."""

    namespace: list[str] | None = Field(default=None, description=_NAMESPACES)
    source_id: str | None = Field(default=None, description="Registration.")
    project: str | None = Field(default=None, description="Project path.")
    reason: IssueCode | None = Field(
        default=None, description="Only entries carrying this reason code."
    )
    origin: IntakeKind | None = Field(
        default=None, description="Only entries found by `poll` or `push`."
    )
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)


class NotIndexedLocationParams(BaseModel):
    """Query parameters of ``GET /api/v1/not-indexed/entry``."""

    source_id: str = Field(description="Registration id of the location.")
    project: str = Field(description="Project path of the location.")
    path: str = Field(description="File path of the location.")
    ref: str = Field(description="Ref of the location.")

    def key(self) -> NotIndexedKey:
        """
        Build the key of the addressed entry.

        :returns: The location as a not-indexed key.
        """
        return NotIndexedKey(self.source_id, self.project, self.path, self.ref)


def namespaces(selected: list[str] | None) -> frozenset[str] | None:
    """
    Turn a repeatable ``namespace`` parameter into a store filter.

    :param selected: The given namespaces, or ``None`` when omitted.
    :returns: The filter; ``None`` (no restriction) when omitted.
    """
    return None if selected is None else frozenset(selected)


read_or_operate = require_any(Permission.READ, Permission.OPERATE)
"""Dependency: the caller holds ``read`` or ``operate``."""


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """
    Build the OpenAPI ``responses`` map for the shared error body.

    Each route picks its own *statuses*; all share one description.
    """
    return {
        status: {"description": "Error body `{detail, code, hint}`."}
        for status in statuses
    }
