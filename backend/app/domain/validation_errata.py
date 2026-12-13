"""
Validation of the erratum-specific frontmatter fields.

Used by :func:`app.domain.validation.parse_fields` for documents that
have ``erratum-for``. :func:`erratum_header` validates ``type``,
``section``, ``reported-by`` and ``date``; :func:`erratum_target`
and :func:`not_self` validate ``erratum-for`` (an erratum may not
correct itself); :func:`erratum_links` drops the decision-only
relationships; :func:`legacy_erratum` rejects the retired
``kind: erratum`` / ``corrects:`` shape and flags the obsolete
``kind`` field. These functions append to a caller-owned issue list
and never raise.

``erratum-for`` is written like any link target (a bare UUID or
``<namespace>:<uuid>``), but errata stay in their namespace:
:func:`foreign_namespace` finds an ``erratum-for`` that names another
namespace, and :func:`cross_namespace_issue` reports it
(``cross_namespace_erratum``); the caller then treats the file as a
decision.

Public API: :func:`erratum_header`, :func:`erratum_target`,
:func:`not_self`, :func:`foreign_namespace`,
:func:`cross_namespace_issue`, :func:`erratum_links`,
:func:`legacy_erratum`.
"""

import functools
import uuid
from collections.abc import Mapping

from app.domain import fields as fv
from app.domain.errata import ErratumHeader
from app.domain.identity import AdrId
from app.domain.issues import Issue, IssueCode, error, warning
from app.domain.values import Links

_LEGACY_ERRATUM_MESSAGE = (
    "`kind: erratum` / `corrects:` is no longer supported; errata use "
    "`erratum-for: <uuid>` with `type`, and body sections 'Original "
    "text' / 'Corrected text' / 'Notes' "
    "(see docs/developer/domain/schema.rst)"
)

_OBSOLETE_KIND_MESSAGE = (
    "`kind` is no longer used: a document is an erratum when it has "
    "`erratum-for`. Remove `kind: decision`."
)


def erratum_header(
    data: Mapping[str, object], issues: list[Issue]
) -> ErratumHeader:
    """
    Validate ``type``, ``section``, ``reported-by`` and ``date``.

    :param data: Frontmatter fields of an erratum.
    :param issues: Issue list to append to.
    :returns: The validated erratum frontmatter.
    """
    if data.get("type") is None:
        issues.append(
            error(
                IssueCode.BAD_ERRATUM_TYPE,
                "`type` is required for errata; use technical or editorial",
            )
        )
        kind = None
    else:
        kind = fv.parse_single(data, "type", fv.parse_erratum_type, issues)
    return ErratumHeader(
        type=kind,
        section=fv.parse_single(data, "section", fv.parse_text, issues),
        reported_by=fv.parse_single(data, "reported-by", fv.parse_text, issues),
        reported_date=fv.parse_single(data, "date", fv.parse_date, issues),
    )


def erratum_target(
    data: Mapping[str, object], namespace: str, issues: list[Issue]
) -> AdrId | None:
    """
    Validate ``erratum-for``, the decision the erratum corrects.

    :param data: Frontmatter fields of an erratum.
    :param namespace: The erratum's namespace; a bare UUID names a
        decision in it.
    :param issues: Issue list to append to.
    :returns: The corrected decision, or ``None``.
    """
    parse = functools.partial(fv.parse_link_target, namespace=namespace)
    target = fv.parse_single(data, "erratum-for", parse, issues)
    if target is None:
        issues.append(
            error(
                IssueCode.ERRATUM_WITHOUT_TARGET,
                "`erratum-for` must be the UUID of the decision this "
                "erratum corrects; the erratum is not linked until it is",
            )
        )
    return target


def not_self(
    adr_uuid: uuid.UUID | None,
    target: AdrId | None,
    issues: list[Issue],
) -> AdrId | None:
    """
    Reject an ``erratum-for`` that names the erratum's own ``uuid``.

    :param adr_uuid: The erratum's own UUID.
    :param target: Its validated ``erratum-for``, in its own namespace.
    :param issues: Issue list to append to.
    :returns: *target*, or ``None`` when it is the erratum itself.
    """
    if target is None or target.uuid != adr_uuid:
        return target
    issues.append(
        error(
            IssueCode.ERRATUM_TARGETS_ITSELF,
            "`erratum-for` is this erratum's own `uuid`; set it to the "
            "UUID of the decision being corrected. The erratum is not "
            "linked until it is",
        )
    )
    return None


def foreign_namespace(data: Mapping[str, object], namespace: str) -> str | None:
    """
    Find the other namespace an ``erratum-for`` names, if any.

    Reports nothing: a malformed value is reported by
    :func:`erratum_target`.

    :param data: Frontmatter fields.
    :param namespace: Namespace of the record.
    :returns: The target's namespace when ``erratum-for`` is a valid
        target in another namespace, else ``None``.
    """
    if data.get("erratum-for") is None:
        return None
    target, _issue = fv.parse_link_target(
        data["erratum-for"], "erratum-for", namespace
    )
    if target is None or target.namespace == namespace:
        return None
    return target.namespace


def cross_namespace_issue(foreign: str, namespace: str) -> Issue:
    """
    Report an ``erratum-for`` that names another namespace.

    :param foreign: The namespace ``erratum-for`` names.
    :param namespace: The record's own namespace.
    :returns: The ``cross_namespace_erratum`` error.
    """
    return error(
        IssueCode.CROSS_NAMESPACE_ERRATUM,
        f"`erratum-for` names namespace `{foreign}`, but an erratum can "
        f"only correct a decision of its own namespace `{namespace}`; "
        "the file is treated as a decision. File the erratum in "
        f"`{foreign}`, or name a decision of `{namespace}`",
    )


def erratum_links(links: Links, issues: list[Issue]) -> Links:
    """
    Drop decision relationships (``updates``/``obsoletes``) of an erratum.

    :param links: The links as authored.
    :param issues: Issue list to append to.
    :returns: Only the ``corrects`` link.
    """
    names = [
        name
        for name, targets in (
            ("updates", links.updates),
            ("obsoletes", links.obsoletes),
        )
        if targets
    ]
    if names:
        shown = " and ".join(f"`{name}`" for name in names)
        issues.append(
            warning(
                IssueCode.ERRATUM_RELATIONSHIP_IGNORED,
                f"{shown} on an erratum is ignored: errata only correct "
                "the decision named in `erratum-for`; remove it, or "
                "record the change in a new decision",
            )
        )
    return Links(corrects=links.corrects)


def legacy_erratum(data: Mapping[str, object], issues: list[Issue]) -> None:
    """
    Reject the retired ``kind: erratum`` / ``corrects:`` shape.

    Also flag the obsolete ``kind`` field.

    Any ``corrects`` key, or a ``kind`` of ``erratum`` (any case), is the
    retired erratum shape and yields one ``legacy_erratum_format`` error.
    A ``kind`` of ``decision`` (any case) is merely obsolete and yields
    a warning; the record stays a normal decision. Any other ``kind``
    value yields ``bad_field_type``.

    :param data: Frontmatter fields.
    :param issues: Issue list to append to.
    """
    kind = data.get("kind")
    kind_text = kind.strip().lower() if isinstance(kind, str) else None
    is_legacy = "corrects" in data or kind_text == "erratum"
    if "kind" in data and kind_text != "erratum":
        if kind_text == "decision":
            issues.append(
                warning(IssueCode.OBSOLETE_KIND_FIELD, _OBSOLETE_KIND_MESSAGE)
            )
        else:
            issues.append(
                error(
                    IssueCode.BAD_FIELD_TYPE,
                    "`kind` is obsolete and no longer read; a document "
                    f"is an erratum when it has `erratum-for`; got "
                    f"{fv.shown(kind)}",
                )
            )
    if is_legacy:
        issues.append(
            error(IssueCode.LEGACY_ERRATUM_FORMAT, _LEGACY_ERRATUM_MESSAGE)
        )
