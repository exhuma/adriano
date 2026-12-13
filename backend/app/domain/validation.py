"""
Validation of a loaded frontmatter mapping against the record schema.

:func:`parse_fields` validates every known field, applies the legacy
mappings (``deprecates`` -> ``obsoletes``, ``signed-off-by`` -> legacy
sign-off) and collects issues in a stable order. It never raises.

A document is an erratum if and only if its frontmatter has
``erratum-for``. Errata use ``type``, ``section``, ``reported-by`` and
``date`` instead of ``decision-date``; those fields on a decision are
reported as unknown. The retired erratum shape (``kind: erratum``,
any case, or any ``corrects:`` key) yields ``legacy_erratum_format``
and creates no link. ``kind`` is obsolete: ``kind: decision`` is
reported with the ``obsolete_kind_field`` warning and the record
stays a normal decision; any other value yields ``bad_field_type``.

An erratum whose ``erratum-for`` is its own ``uuid`` yields the
``erratum_targets_itself`` error and has no ``corrects`` link (it is
still stored and browseable). ``updates``/``obsoletes`` are decision
relationships: on an erratum they are validated, then dropped with the
``erratum_relationship_ignored`` warning. Whether ``erratum-for``
names another erratum needs the target's kind and is checked at read
time (``erratum_target_is_erratum``).

``updates``, ``obsoletes`` and ``erratum-for`` name a bare UUID of
the record's own namespace or ``<namespace>:<uuid>``
(:func:`app.domain.fields.parse_link_target`): :func:`parse_fields`
turns them into :class:`~app.domain.identity.AdrId` targets. Errata
stay in their namespace: an ``erratum-for`` naming another namespace
yields ``cross_namespace_erratum`` and the file is treated as a
decision, like the retired erratum shape; its erratum fields are then
ignored without an ``unknown_field`` warning each.

``draft`` marks a decision or an erratum as a draft. Only a YAML
boolean is accepted; any other value yields ``bad_field_type`` and the
record is treated as a draft (fail closed), so a typo never makes a
draft decidable.

The erratum-specific fields are validated in
:mod:`app.domain.validation_errata`.

Public API: :data:`KNOWN_FIELDS`, :data:`DECISION_FIELDS`,
:data:`ERRATUM_FIELDS`, :data:`LEGACY_ERRATUM_FIELDS`,
:class:`FieldValues`, :func:`parse_fields`.
"""

import datetime
import uuid
from collections.abc import Mapping
from dataclasses import dataclass

from app.domain import fields as fv
from app.domain import validation_errata as ve
from app.domain.errata import ErratumHeader
from app.domain.identity import AdrId
from app.domain.issues import Issue, IssueCode, error, warning
from app.domain.values import Links

_LINK_FIELDS = frozenset({"updates", "obsoletes", "deprecates"})
_COMMON_FIELDS = _LINK_FIELDS | {"uuid", "title", "draft", "signed-off-by"}

#: Frontmatter fields understood on a decision.
DECISION_FIELDS = _COMMON_FIELDS | {"decision-date"}

#: Frontmatter fields understood on an erratum.
ERRATUM_FIELDS = _COMMON_FIELDS | {
    "erratum-for",
    "type",
    "section",
    "reported-by",
    "date",
}

#: Frontmatter fields understood by the catalog.
KNOWN_FIELDS = DECISION_FIELDS | ERRATUM_FIELDS

#: Fields of the retired erratum shape (``legacy_erratum_format``).
LEGACY_ERRATUM_FIELDS = frozenset({"kind", "corrects"})


@dataclass(frozen=True, slots=True)
class FieldValues:
    """
    Validated frontmatter values plus the issues found.

    :param adr_uuid: Record UUID, ``None`` if missing or invalid.
    :param title: Explicit title, if valid.
    :param decision_date: Authored decision date (the report ``date``
        for an erratum), if valid.
    :param erratum: Erratum frontmatter, ``None`` for a decision.
    :param links: Outbound links; empty when there is no valid UUID.
    :param legacy_signoff: Legacy ``signed-off-by`` entries.
    :param issues: Issues in a stable order.
    :param draft: Whether the record is a draft (also when ``draft``
        has an invalid value).
    """

    adr_uuid: uuid.UUID | None
    title: str | None
    decision_date: datetime.date | None
    erratum: ErratumHeader | None
    links: Links
    legacy_signoff: tuple[str, ...]
    issues: tuple[Issue, ...]
    draft: bool = False

    @classmethod
    def empty(cls) -> FieldValues:
        """
        Build the values used when the frontmatter could not be read.

        :returns: Values for a decision with no UUID and no links.
        """
        return cls(None, None, None, None, Links(), (), ())


def _uuid_field(
    data: Mapping[str, object], issues: list[Issue]
) -> uuid.UUID | None:
    """
    Validate the required ``uuid`` field.

    :param data: Frontmatter fields.
    :param issues: Issue list to append to.
    :returns: The UUID, or ``None`` if missing or invalid.
    """
    if data.get("uuid") is None:
        issues.append(
            error(
                IssueCode.MISSING_UUID,
                "`uuid` is missing; add a UUID so the record can be "
                "linked and approved",
            )
        )
        return None
    return fv.parse_single(data, "uuid", fv.parse_uuid, issues)


def _draft(data: Mapping[str, object], issues: list[Issue]) -> bool:
    """
    Read the ``draft`` flag, failing closed on an invalid value.

    :param data: Frontmatter fields.
    :param issues: Issue list to append to.
    :returns: The flag; ``False`` when absent, ``True`` when invalid.
    """
    if "draft" not in data:
        return False
    value, issue = fv.parse_flag(data["draft"], "draft")
    if issue is not None:
        issues.append(issue)
    return True if value is None else value


def _date_field(
    data: Mapping[str, object],
    inferred: datetime.date | None,
    issues: list[Issue],
) -> datetime.date | None:
    """
    Validate ``decision-date`` and warn when it is absent.

    :param data: Frontmatter fields.
    :param inferred: Date from the filename, mentioned in the warning.
    :param issues: Issue list to append to.
    :returns: The authored date, or ``None``.
    """
    if data.get("decision-date") is not None:
        return fv.parse_single(data, "decision-date", fv.parse_date, issues)
    hint = (
        f"; the filename date {inferred.isoformat()} is shown as inferred"
        if inferred is not None
        else ""
    )
    issues.append(
        warning(IssueCode.MISSING_DATE, f"`decision-date` is missing{hint}")
    )
    return None


def _obsoletes(
    data: Mapping[str, object], namespace: str, issues: list[Issue]
) -> tuple[AdrId, ...]:
    """
    Merge ``obsoletes`` with the legacy ``deprecates`` alias.

    :param data: Frontmatter fields.
    :param namespace: Namespace of the record.
    :param issues: Issue list to append to.
    :returns: The combined, de-duplicated targets.
    """
    obsoletes = fv.parse_link_list_field(data, "obsoletes", namespace, issues)
    if "deprecates" not in data:
        return obsoletes
    issues.append(
        warning(
            IssueCode.LEGACY_ALIAS,
            "`deprecates` is a legacy alias; use `obsoletes` instead",
        )
    )
    legacy = fv.parse_link_list_field(data, "deprecates", namespace, issues)
    return obsoletes + tuple(t for t in legacy if t not in obsoletes)


def _is_erratum(
    data: Mapping[str, object], namespace: str, issues: list[Issue]
) -> bool:
    """
    Tell whether the document is an erratum of its own namespace.

    :param data: Frontmatter fields.
    :param namespace: Namespace of the record.
    :param issues: Issue list to append ``cross_namespace_erratum`` to.
    :returns: ``True`` with ``erratum-for``, unless it names another
        namespace (the file is then treated as a decision).
    """
    if "erratum-for" not in data:
        return False
    foreign = ve.foreign_namespace(data, namespace)
    if foreign is None:
        return True
    issues.append(ve.cross_namespace_issue(foreign, namespace))
    return False


def _signoff(
    data: Mapping[str, object], issues: list[Issue]
) -> tuple[str, ...]:
    """
    Read the legacy ``signed-off-by`` field.

    :param data: Frontmatter fields.
    :param issues: Issue list to append to.
    :returns: The unverified sign-off entries.
    """
    if "signed-off-by" not in data:
        return ()
    issues.append(
        warning(
            IssueCode.LEGACY_SIGNOFF,
            '`signed-off-by` is legacy and shown as "Legacy sign-off '
            '(unverified)"; it is not an approval',
        )
    )
    if data["signed-off-by"] is None:
        return ()
    values, found = fv.parse_text_list(data["signed-off-by"], "signed-off-by")
    issues.extend(found)
    return values


_UNKNOWN_HINTS = {
    "decision-date": "; errata use `date` for the report date",
    **{
        name: "; it is only used by errata (with `erratum-for`)"
        for name in ERRATUM_FIELDS - DECISION_FIELDS
    },
}


def _unknown_fields(
    data: Mapping[str, object], is_erratum: bool
) -> list[Issue]:
    """
    Report fields the catalog does not understand for this record kind.

    Legacy erratum fields are reported by
    :func:`app.domain.validation_errata.legacy_erratum`; the erratum
    fields of a file treated as a decision because its ``erratum-for``
    names another namespace are explained by ``cross_namespace_erratum``.

    :param data: Frontmatter fields.
    :param is_erratum: Whether the record is an erratum.
    :returns: One warning per unknown field.
    """
    if is_erratum:
        allowed = ERRATUM_FIELDS
    elif "erratum-for" in data:
        allowed = KNOWN_FIELDS
    else:
        allowed = DECISION_FIELDS
    return [
        warning(
            IssueCode.UNKNOWN_FIELD,
            f"unknown field `{name}` is ignored{_UNKNOWN_HINTS.get(name, '')}",
        )
        for name in data
        if name not in allowed and name not in LEGACY_ERRATUM_FIELDS
    ]


def parse_fields(
    data: Mapping[str, object],
    inferred: datetime.date | None,
    *,
    namespace: str,
) -> FieldValues:
    """
    Validate all known frontmatter fields.

    :param data: Frontmatter fields.
    :param inferred: Date from the filename.
    :param namespace: Namespace of the record; bare link targets
        resolve into it.
    :returns: The validated values and issues.
    """
    issues: list[Issue] = []
    adr_uuid = _uuid_field(data, issues)
    title = fv.parse_single(data, "title", fv.parse_text, issues)
    draft = _draft(data, issues)
    is_erratum = _is_erratum(data, namespace, issues)
    if is_erratum:
        erratum = ve.erratum_header(data, issues)
        decision_date = erratum.reported_date
        corrects = ve.not_self(
            adr_uuid, ve.erratum_target(data, namespace, issues), issues
        )
    else:
        erratum = None
        decision_date = _date_field(data, inferred, issues)
        corrects = None
    ve.legacy_erratum(data, issues)
    links = Links(
        updates=fv.parse_link_list_field(data, "updates", namespace, issues),
        obsoletes=_obsoletes(data, namespace, issues),
        corrects=corrects,
    )
    if is_erratum:
        links = ve.erratum_links(links, issues)
    signoff = _signoff(data, issues)
    issues.extend(_unknown_fields(data, is_erratum))
    return FieldValues(
        adr_uuid=adr_uuid,
        title=title,
        decision_date=decision_date,
        erratum=erratum,
        links=links if adr_uuid is not None else Links(),
        legacy_signoff=signoff,
        issues=tuple(issues),
        draft=draft,
    )
