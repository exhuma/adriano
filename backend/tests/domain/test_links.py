"""
Tests for link targets across namespaces (``app.domain.fields``).

A link target is a bare UUID of the record's own namespace or
``<namespace>:<uuid>``; ``erratum-for`` must stay in the own namespace,
otherwise the file is treated as a decision.
"""

import uuid

import pytest

from app.domain.identity import AdrId
from app.domain.issues import IssueCode, Severity
from app.domain.records import parse_record
from app.domain.values import Links, RecordKind
from app.errors import ValidationFailedError
from app.services.ingest import IncomingDocument, prepare_document
from app.services.intake_checks import CandidateSubmission, check_document
from tests.domain.test_errata import BODY, ERRATUM_UUID, TARGET_UUID
from tests.domain.test_records import (
    NAME,
    NS,
    UUID_A,
    UUID_B,
    UUID_C,
    codes,
    doc,
    issue_for,
)

OWN_B = AdrId(NS, uuid.UUID(UUID_B))
FAR_C = AdrId("far-away", uuid.UUID(UUID_C))


@pytest.mark.parametrize(
    "field", ["updates", "obsoletes", "deprecates"], ids=str
)
def test_link_fields_accept_bare_and_qualified_targets(field: str) -> None:
    """Ensure a bare UUID is the own namespace and ``ns:uuid`` another."""
    raw = doc(
        f"uuid: {UUID_A}\ndecision-date: 2024-12-24\n"
        f"{field}: [{UUID_B}, far-away:{UUID_C}]\n"
    )

    record = parse_record(raw, filename=NAME, namespace=NS)

    targets = record.links.pairs()
    assert [target for _type, target in targets] == [OWN_B, FAR_C]
    assert IssueCode.BAD_UUID not in codes(record.issues)


def test_own_namespace_written_out_is_the_bare_uuid() -> None:
    """Ensure ``<own>:<uuid>`` equals the bare UUID and is de-duplicated."""
    raw = doc(
        f"uuid: {UUID_A}\ndecision-date: 2024-12-24\n"
        f"updates: [{NS}:{UUID_B}, {UUID_B}]\nobsoletes: {NS}:{UUID_C}\n"
    )

    record = parse_record(raw, filename=NAME, namespace=NS)

    assert record.links == Links(
        updates=(OWN_B,), obsoletes=(AdrId(NS, uuid.UUID(UUID_C)),)
    )
    assert record.issues == ()


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (f"Far-Away:{UUID_C}", "invalid namespace 'Far-Away'"),
        (f"-far:{UUID_C}", "invalid namespace '-far'"),
        (f"':{UUID_C}'", "invalid namespace ''"),
        ("far-away:nope", "`<namespace>:<uuid>`"),
        (f"far:away:{UUID_C}", "`<namespace>:<uuid>`"),
    ],
    ids=["upper-case", "leading-hyphen", "empty", "bad-uuid", "two-colons"],
)
def test_malformed_target_is_a_bad_uuid(value: str, shown: str) -> None:
    """Ensure a malformed namespace or UUID is dropped like a bad UUID."""
    raw = doc(
        f"uuid: {UUID_A}\ndecision-date: 2024-12-24\n"
        f"updates: [{UUID_B}, {value}]\n"
    )

    record = parse_record(raw, filename=NAME, namespace=NS)

    issue = issue_for(record.issues, IssueCode.BAD_UUID)
    assert issue.severity is Severity.ERROR
    assert "`updates`" in issue.message
    assert shown in issue.message
    assert record.links.updates == (OWN_B,)


def _erratum(target: str) -> bytes:
    """
    Build an erratum file with a chosen ``erratum-for``.

    :param target: The ``erratum-for`` value.
    :returns: The encoded file.
    """
    return (
        f"---\nuuid: {ERRATUM_UUID}\nerratum-for: {target}\n"
        f"type: technical\nsection: Ports\nreported-by: Ops\n"
        f"date: 2025-05-01\nupdates: [{UUID_B}]\n---\n{BODY}"
    ).encode()


def test_erratum_for_own_namespace_written_out_is_an_erratum() -> None:
    """Ensure ``erratum-for: <own>:<uuid>`` corrects the own decision."""
    record = parse_record(
        _erratum(f"{NS}:{TARGET_UUID}"), filename=NAME, namespace=NS
    )

    assert record.record_kind is RecordKind.ERRATUM
    assert record.links.corrects == AdrId(NS, uuid.UUID(TARGET_UUID))


def test_erratum_target_other_namespace_is_a_decision() -> None:
    """Ensure ``erratum-for`` naming another namespace makes a decision."""
    record = parse_record(
        _erratum(f"far-away:{TARGET_UUID}"), filename=NAME, namespace=NS
    )

    assert codes(record.issues) == [
        IssueCode.ERRATUM_TARGET_OTHER_NAMESPACE,
        IssueCode.MISSING_DATE,
    ]
    issue = record.issues[0]
    assert issue.severity is Severity.ERROR
    assert "`far-away`" in issue.message
    assert f"`{NS}`" in issue.message
    assert "treated as a decision" in issue.message
    assert record.record_kind is RecordKind.DECISION
    assert record.erratum is None
    assert record.links == Links(updates=(OWN_B,))


def test_erratum_target_other_namespace_target_is_not_self() -> None:
    """Ensure the own UUID in another namespace is not "targets itself"."""
    record = parse_record(
        _erratum(f"far-away:{ERRATUM_UUID}"), filename=NAME, namespace=NS
    )

    assert IssueCode.ERRATUM_TARGETS_ITSELF not in codes(record.issues)
    assert record.record_kind is RecordKind.DECISION


def _submit(raw: bytes) -> None:
    """
    Run the push intake document check on a file of namespace ``NS``.

    :param raw: File bytes.
    :raises ValidationFailedError: If the push would be refused.
    """
    document = IncomingDocument(
        source_id="central",
        namespace=NS,
        project="platform",
        path=NAME,
        ref="feature",
        content=raw,
    )
    submission = CandidateSubmission(
        source_id="central",
        project="platform",
        adr_uuid=uuid.UUID(ERRATUM_UUID),
        ref="feature",
        content=raw.decode(),
    )
    check_document(prepare_document(document), submission)


def test_push_refuses_a_malformed_target_and_accepts_qualified() -> None:
    """Ensure push intake applies the same link rules as polling."""
    good = _erratum(f"far-away:{TARGET_UUID}")
    bad = _erratum(f"Far-Away:{TARGET_UUID}")

    _submit(good)
    with pytest.raises(ValidationFailedError) as caught:
        _submit(bad)

    assert caught.value.code == "invalid_document"
