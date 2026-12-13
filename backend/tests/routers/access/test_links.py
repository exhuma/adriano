"""
Links across namespaces on the detail page, per reader.

Namespaces, registrations and roles come from
:mod:`tests.routers.access.support`: ``reader-a`` reads A (``test``),
``reader-b`` reads B (``second``). A reader of both sees a link across
namespaces in full, both ways. A reader of A gets placeholders for B
(checked in :mod:`tests.routers.access.test_records`), no placeholder
for a dormant link from B, and the read-time issues only where they
reveal nothing about B.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.support import A, B
from tests.routers.approval.support import as_user
from tests.routers.conftest import adr, get_detail, seed

A1 = uuid.UUID("a1a1a1a1-0000-4000-8000-000000000001")
A2 = uuid.UUID("a1a1a1a1-0000-4000-8000-000000000002")
A3 = uuid.UUID("a1a1a1a1-0000-4000-8000-000000000003")
B1 = uuid.UUID("b1b1b1b1-0000-4000-8000-000000000001")
B2 = uuid.UUID("b1b1b1b1-0000-4000-8000-000000000002")
#: UUIDs no record holds.
GONE_A = uuid.UUID("a1a1a1a1-0000-4000-8000-0000000000ff")
GONE_B = uuid.UUID("b1b1b1b1-0000-4000-8000-0000000000ff")

BOTH = ("reader-a", "reader-b")
ONLY_A = ("reader-a",)


@pytest.fixture
def linked(client: TestClient, provider: PostgresStoreProvider) -> TestClient:
    """
    Publish A and B records that link to each other.

    A1 updates B1 and B1 obsoletes A1; the draft B2 obsoletes A2; A3
    links to an unknown namespace and to UUIDs nobody holds in A and B.

    :param client: Test client.
    :param provider: Store provider.
    :returns: The client.
    """
    gone = f"updates: [nowhere:{GONE_A}, {B}:{GONE_B}, {GONE_A}]\n"
    with provider.lock_registration("central") as store:
        for adr_uuid, extra in (
            (A1, f"updates: [{B}:{B1}]\n"),
            (A2, ""),
            (A3, gone),
        ):
            seed(
                store,
                path=f"doc/decisions/{adr_uuid}.md",
                content=adr(adr_uuid, title=f"A {adr_uuid}", extra=extra),
            )
    with provider.lock_registration("remote") as store:
        for adr_uuid, extra in (
            (B1, f"obsoletes: [{A}:{A1}]\n"),
            (B2, f"draft: true\nobsoletes: [{A}:{A2}]\n"),
        ):
            seed(
                store,
                source_id="remote",
                path=f"doc/decisions/{adr_uuid}.md",
                content=adr(adr_uuid, title=f"B {adr_uuid}", extra=extra),
            )
    return client


def _detail(
    client: TestClient, roles: tuple[str, ...], adr_uuid: uuid.UUID, ns: str
) -> Any:
    """
    Read a detail page as a reader with *roles*.

    :param client: Test client.
    :param roles: The reader's roles.
    :param adr_uuid: The record's UUID.
    :param ns: The record's namespace.
    :returns: The JSON body.
    """
    as_user(client, sub="reader", roles=roles)
    return get_detail(client, adr_uuid, namespace=ns)


def test_reader_of_both_sees_links_both_ways(linked: TestClient) -> None:
    """Ensure a link across namespaces resolves in full for a reader of both."""
    here = _detail(linked, BOTH, A1, A)
    there = _detail(linked, BOTH, B1, B)

    assert here["outbound_links"] == [
        {
            "link_type": "updates",
            "target_namespace": B,
            "target_uuid": str(B1),
            "resolved": True,
            "target_title": f"B {B1}",
            "restricted": False,
        }
    ]
    assert here["inbound_links"] == [
        {
            "link_type": "obsoleted_by",
            "source_namespace": B,
            "source_uuid": str(B1),
            "source_title": f"B {B1}",
            "draft": False,
            "restricted": False,
        }
    ]
    assert here["status"] == "obsoleted"
    assert [
        (link["source_namespace"], link["source_uuid"], link["restricted"])
        for link in there["inbound_links"]
    ] == [(A, str(A1), False)]
    assert there["outbound_links"][0]["target_title"] == f"A {A1}"
    assert there["status"] == "updated"


@pytest.mark.parametrize(
    ("roles", "inbound", "status"),
    [(ONLY_A, [], "active"), (BOTH, [(str(B2), True, False)], "active")],
    ids=["reader-of-a", "reader-of-both"],
)
def test_dormant_link_from_b(
    linked: TestClient,
    roles: tuple[str, ...],
    inbound: list[tuple[str, bool, bool]],
    status: str,
) -> None:
    """Ensure a draft's link has no effect, and no placeholder hides it."""
    detail = _detail(linked, roles, A2, A)

    assert [
        (link["source_uuid"], link["draft"], link["restricted"])
        for link in detail["inbound_links"]
    ] == inbound
    assert detail["status"] == status


def _issues(detail: Any) -> list[tuple[str, str]]:
    """
    List the read-time link issues of a detail page.

    :param detail: The JSON body.
    :returns: ``(code, message)`` of each issue.
    """
    return [(issue["code"], issue["message"]) for issue in detail["issues"]]


def test_unknown_namespace_is_a_read_time_issue(linked: TestClient) -> None:
    """Ensure a link into an unconfigured namespace is flagged as such."""
    detail = _detail(linked, ONLY_A, A3, A)

    unknown = [
        message
        for code, message in _issues(detail)
        if code == "unknown_namespace"
    ]
    assert unknown == [
        f"`updates` target nowhere:{GONE_A} is in the unknown namespace "
        "`nowhere`; check the namespace id"
    ]
    nowhere = detail["outbound_links"][0]
    assert (nowhere["resolved"], nowhere["restricted"]) == (False, False)


@pytest.mark.parametrize(
    ("roles", "missing"),
    [(ONLY_A, [str(GONE_A)]), (BOTH, [f"{B}:{GONE_B}", str(GONE_A)])],
    ids=["reader-of-a", "reader-of-both"],
)
def test_missing_target_only_in_readable_namespaces(
    linked: TestClient, roles: tuple[str, ...], missing: list[str]
) -> None:
    """Ensure "not found" never tells a reader of A about B."""
    detail = _detail(linked, roles, A3, A)

    found = [
        message.split()[2]
        for code, message in _issues(detail)
        if code == "missing_target"
    ]
    assert found == missing
    hidden = detail["outbound_links"][1]
    assert (hidden["target_uuid"], hidden["restricted"]) == (
        str(GONE_B),
        roles == ONLY_A,
    )
