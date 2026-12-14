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

from app.domain.visibility import Visibility
from app.services.ingest import (
    IncomingDocument,
    ingest_document,
    prepare_document,
)
from app.storage.port import RecordState, RegistrationConfig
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

#: A namespace that still has rows but is no longer configured.
REMOVED = "removed"
REMOVED_LINKER = uuid.UUID("c1c1c1c1-0000-4000-8000-000000000001")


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


def _publish_in_removed_namespace(
    provider: PostgresStoreProvider, extra: str
) -> None:
    """
    Publish an ADR in a namespace removed from ``catalog.yaml``.

    Its registration is stored the way a sync leaves one that is no
    longer configured: disabled, its rows kept.

    :param provider: Store provider.
    :param extra: Extra frontmatter lines (its links).
    """
    with provider.unit_of_work() as store:
        stored = store.list_registrations(
            visibility=Visibility.internal([A, B])
        )
        store.sync_registrations(
            [
                *(
                    RegistrationConfig(
                        id=row.id,
                        namespace=row.namespace,
                        type=row.type,
                        config=row.config,
                        enabled=row.enabled,
                        config_error=row.config_error,
                    )
                    for row in stored
                ),
                RegistrationConfig(
                    id="removed-src",
                    namespace=REMOVED,
                    type="filesystem",
                    config={},
                    enabled=False,
                ),
            ]
        )
    document = IncomingDocument(
        source_id="removed-src",
        namespace=REMOVED,
        project="platform",
        path=f"doc/decisions/{REMOVED_LINKER}.md",
        ref="local",
        content=adr(REMOVED_LINKER, title="Removed", extra=extra),
        change_token="1:1",
    )
    with provider.lock_registration("removed-src") as store:
        ingest_document(
            store, prepare_document(document), RecordState.PUBLISHED
        )


@pytest.mark.parametrize(
    "roles", [ONLY_A, ("admin",)], ids=["reader-of-a", "admin"]
)
def test_linker_in_a_removed_namespace_changes_nothing(
    linked: TestClient, provider: PostgresStoreProvider, roles: tuple[str, ...]
) -> None:
    """Ensure rows of a namespace no longer configured are invisible to all."""
    _publish_in_removed_namespace(provider, f"obsoletes: [{A}:{A3}]\n")

    detail = _detail(linked, roles, A3, A)

    assert (detail["status"], detail["inbound_links"]) == ("active", [])


def _issues(detail: Any) -> list[tuple[str, str]]:
    """
    List the read-time link issues of a detail page.

    :param detail: The JSON body.
    :returns: ``(code, message)`` of each issue.
    """
    return [(issue["code"], issue["message"]) for issue in detail["issues"]]


def _unknown_namespaces(detail: Any) -> list[str]:
    """
    List the ``unknown_namespace`` messages of a detail page.

    :param detail: The JSON body.
    :returns: The messages.
    """
    return [
        message
        for code, message in _issues(detail)
        if code == "unknown_namespace"
    ]


def test_unknown_namespace_is_a_read_time_issue(linked: TestClient) -> None:
    """Ensure a reader of every namespace learns that one is unknown."""
    detail = _detail(linked, BOTH, A3, A)

    assert _unknown_namespaces(detail) == [
        f"`updates` target nowhere:{GONE_A} is in the unknown namespace "
        "`nowhere`; check the namespace id"
    ]
    nowhere = detail["outbound_links"][0]
    assert (nowhere["resolved"], nowhere["restricted"]) == (False, True)


def test_reader_of_a_cannot_tell_unknown_from_hidden_namespaces(
    linked: TestClient,
) -> None:
    """Ensure links into ``nowhere`` and into B look alike, with no issue."""
    detail = _detail(linked, ONLY_A, A3, A)

    nowhere, hidden = (
        {
            key: value
            for key, value in link.items()
            if key not in ("target_namespace", "target_uuid")
        }
        for link in detail["outbound_links"][:2]
    )
    assert (
        nowhere
        == hidden
        == {
            "link_type": "updates",
            "resolved": False,
            "target_title": None,
            "restricted": True,
        }
    )
    assert _unknown_namespaces(detail) == []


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
