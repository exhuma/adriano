"""
The record detail of a public namespace at the published level.

Each test stores what it needs in P on top of the shared data
(:mod:`tests.routers.access.public.support`), with the hidden parts
carrying :data:`~tests.routers.access.public.support.P_HIDDEN`. A
caller who sees P at the published level gets published rows only:
siblings and errata without candidates, no competing candidate, a
divergence that names no candidate row, inbound links from published
rows of P like any visible link, placeholders for linkers in A and B
that name neither namespace, published drafts marked as drafts, and no
freshness or source location. A reader of P (``admin``) is the control.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.storage.port import RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    P_HIDDEN,
    P_PUB,
    P_SOURCE_URL,
    P,
    private_leaks,
)
from tests.routers.access.support import A_PUB, B_TARGET, CANARY, A, B
from tests.routers.approval.support import as_user
from tests.routers.conftest import adr, erratum, record_path, seed
from tests.storage.conftest import new_decision

P_ERRATUM = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000e1")
P_PROPOSED_ERRATUM = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000e2")
P_DIVERGED = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000d1")
P_LINKER = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000a1")
P_PUBLISHED_DRAFT = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000f1")
P_TO_B = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000b1")
A_TO_P = uuid.UUID("a0a0a0a0-0000-4000-8000-0000000000d1")
B_TO_P = uuid.UUID("b0b0b0b0-0000-4000-8000-0000000000d1")


def _as(client: TestClient, who: str) -> TestClient:
    """
    Make the anonymous client ``nobody``, ``admin`` or keep it.

    :param client: The anonymous client.
    :param who: ``anonymous``, ``nobody`` or ``admin``.
    :returns: The client.
    """
    if who != "anonymous":
        as_user(client, sub=who, roles=(who,))
    return client


def _detail(client: TestClient, adr_uuid: uuid.UUID) -> dict[str, Any]:
    """
    Read the detail of a record of P.

    :param client: Test client.
    :param adr_uuid: The record's UUID.
    :returns: The detail.
    """
    response = client.get(record_path(adr_uuid, namespace=P))
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def with_errata(
    anonymous: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Publish and accept an erratum of P's record, and propose another.

    :param anonymous: The anonymous client.
    :param provider: Store provider.
    :returns: The client.
    """
    with provider.lock_registration("opensrc") as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/errata/2024-01-02-e.md",
            content=erratum(P_ERRATUM, P_PUB, title="Published erratum"),
        )
        published = store.get_published(
            AdrId(P, P_ERRATUM), visibility=Visibility.internal([P])
        )
        assert published is not None
        store.append_decision(new_decision(published.id, published.digest))
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/errata/2024-01-03-e.md",
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=erratum(
                P_PROPOSED_ERRATUM, P_PUB, title=f"{P_HIDDEN} erratum"
            ),
        )
    return anonymous


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_siblings_and_errata_are_published_rows(
    with_errata: TestClient, who: str
) -> None:
    """Ensure no candidate row or erratum, and the errata's outcomes."""
    client = _as(with_errata, who)

    detail = _detail(client, P_PUB)

    assert detail["siblings"] == []
    assert [
        (e["adr_uuid"], e["kind"], e["approval_state"])
        for e in detail["errata"]
    ] == [(str(P_ERRATUM), "published", "accepted")]
    summary = detail["errata_summary"]
    assert (summary["verified"], summary["proposed"]) == (1, 0)
    assert detail["approval"]["competing_candidates"] == []
    assert private_leaks(client.get(record_path(P_PUB, namespace=P))) == []


def test_reader_sees_the_candidate_rows(with_errata: TestClient) -> None:
    """Ensure a reader of P gets the candidates (control)."""
    detail = _detail(_as(with_errata, "admin"), P_PUB)

    assert [(s["kind"], s["ref"]) for s in detail["siblings"]] == [
        ("candidate", "feature")
    ]
    assert {e["adr_uuid"] for e in detail["errata"]} == {
        str(P_ERRATUM),
        str(P_PROPOSED_ERRATUM),
    }
    assert [c["ref"] for c in detail["approval"]["competing_candidates"]] == [
        "feature"
    ]


#: The candidate row of :data:`P_DIVERGED` that holds the accepted
#: revision.
DIVERGED_CANDIDATE = {
    "namespace": P,
    "adr_uuid": str(P_DIVERGED),
    "ref": "feature",
}


@pytest.fixture
def diverged(
    anonymous: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Publish a record of P whose accepted revision is only a candidate.

    :param anonymous: The anonymous client.
    :param provider: Store provider.
    :returns: The client.
    """
    path = "doc/decisions/diverged.md"
    with provider.lock_registration("opensrc") as store:
        seed(
            store,
            source_id="opensrc",
            path=path,
            content=adr(P_DIVERGED, title="Diverged"),
        )
        seed(
            store,
            source_id="opensrc",
            path=path,
            ref="feature",
            kind=RecordState.CANDIDATE,
            content=adr(P_DIVERGED, title=f"{P_HIDDEN} accepted candidate"),
        )
        candidate = store.get_candidate(
            AdrId(P, P_DIVERGED), "feature", visibility=Visibility.internal([P])
        )
        assert candidate is not None
        store.append_decision(new_decision(candidate.id, candidate.digest))
    return anonymous


@pytest.mark.parametrize(
    ("who", "rows"),
    [
        ("anonymous", []),
        ("nobody", []),
        ("admin", [DIVERGED_CANDIDATE]),
    ],
)
def test_divergence_names_no_candidate_row_at_the_published_level(
    diverged: TestClient, who: str, rows: list[dict[str, str]]
) -> None:
    """Ensure the divergence stays, but its candidate row is not named."""
    client = _as(diverged, who)

    approval = _detail(client, P_DIVERGED)["approval"]

    assert approval["divergence"]["kind"] == "published_not_accepted"
    assert approval["divergence"]["other_rows"] == rows
    assert approval["state"] == "changed_since_acceptance"


@pytest.fixture
def linked(
    anonymous: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Publish a record of P that updates P's and A's published records.

    :param anonymous: The anonymous client.
    :param provider: Store provider.
    :returns: The client.
    """
    with provider.lock_registration("opensrc") as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/linker.md",
            content=adr(
                P_LINKER,
                title="Open linker",
                extra=f"updates: [{A}:{A_PUB}, {P}:{P_PUB}]\n",
            ),
        )
    return anonymous


def _from_open(detail: dict[str, Any]) -> list[tuple[Any, ...]]:
    """
    List the inbound links of a detail that come from P.

    :param detail: The detail.
    :returns: Type, UUID, title and whether restricted, per link.
    """
    return [
        (
            link["link_type"],
            link["source_uuid"],
            link["source_title"],
            link["restricted"],
        )
        for link in detail["inbound_links"]
        if link["source_namespace"] == P
    ]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_linker_is_a_visible_link(
    linked: TestClient, who: str
) -> None:
    """Ensure a linker seen at the published level is no placeholder."""
    detail = _detail(_as(linked, who), P_PUB)

    assert _from_open(detail) == [
        ("updated_by", str(P_LINKER), "Open linker", False)
    ]


def test_linker_of_a_public_namespace_is_visible_to_a_reader_of_a(
    linked: TestClient,
) -> None:
    """Ensure the reader of A sees P's linker in full, not redacted."""
    as_user(linked, sub="reader", roles=("reader-a",))

    response = linked.get(record_path(A_PUB))

    assert response.status_code == 200, response.text
    assert _from_open(response.json()) == [
        ("updated_by", str(P_LINKER), "Open linker", False)
    ]


@pytest.fixture
def linked_privately(
    anonymous: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Link P's published record from B and A, and B's from P.

    A record of B updates P's record and a record of A obsoletes it; a
    record of P updates B's :data:`B_TARGET`.

    :param anonymous: The anonymous client.
    :param provider: Store provider.
    :returns: The client.
    """
    path = "doc/decisions/across.md"
    for source_id, adr_uuid, title, extra in (
        ("remote", B_TO_P, f"{CANARY} to open", f"updates: [{P}:{P_PUB}]"),
        ("central", A_TO_P, "Alpha to open", f"obsoletes: [{P}:{P_PUB}]"),
        ("opensrc", P_TO_B, "Open to B", f"updates: [{B}:{B_TARGET}]"),
    ):
        with provider.lock_registration(source_id) as store:
            seed(
                store,
                source_id=source_id,
                path=path,
                content=adr(adr_uuid, title=title, extra=f"{extra}\n"),
            )
    return anonymous


def _unnamed(link_type: str) -> dict[str, Any]:
    """
    Build an inbound placeholder that names no namespace.

    :param link_type: ``updated_by`` or ``obsoleted_by``.
    :returns: The placeholder as the API renders it.
    """
    return {
        "link_type": link_type,
        "source_namespace": None,
        "source_uuid": None,
        "source_title": None,
        "draft": False,
        "restricted": True,
    }


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_level_names_no_linker_namespace(
    linked_privately: TestClient, who: str
) -> None:
    """Ensure linkers in A and B count, without naming their namespace."""
    client = _as(linked_privately, who)

    response = client.get(record_path(P_PUB, namespace=P))

    assert response.status_code == 200, response.text
    detail = response.json()
    assert (detail["status"], detail["inbound_links"]) == (
        "obsoleted",
        [_unnamed("obsoleted_by"), _unnamed("updated_by")],
    )
    assert private_leaks(response) == []


def test_reader_of_a_gets_no_namespace_of_b_at_the_published_level(
    linked_privately: TestClient,
) -> None:
    """Ensure the reader of A sees A's linker, and B's names nothing."""
    as_user(linked_privately, sub="reader", roles=("reader-a",))

    detail = _detail(linked_privately, P_PUB)

    assert detail["inbound_links"] == [
        {
            "link_type": "obsoleted_by",
            "source_namespace": A,
            "source_uuid": str(A_TO_P),
            "source_title": "Alpha to open",
            "draft": False,
            "restricted": False,
        },
        _unnamed("updated_by"),
    ]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_outbound_placeholder_keeps_the_target_namespace(
    linked_privately: TestClient, who: str
) -> None:
    """Ensure a link into B names B, as P's document does."""
    client = _as(linked_privately, who)

    response = client.get(record_path(P_TO_B, namespace=P))

    assert response.status_code == 200, response.text
    assert response.json()["outbound_links"] == [
        {
            "link_type": "updates",
            "target_namespace": B,
            "target_uuid": str(B_TARGET),
            "resolved": False,
            "target_title": None,
            "restricted": True,
        }
    ]
    assert private_leaks(response) == []


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_draft_is_visible_and_marked(
    anonymous: TestClient,
    provider: PostgresStoreProvider,
    who: str,
) -> None:
    """Ensure a published draft shows at the published level as a draft."""
    with provider.lock_registration("opensrc") as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/published-draft.md",
            content=adr(
                P_PUBLISHED_DRAFT,
                title="Published draft",
                extra="draft: true\n",
            ),
        )
    client = _as(anonymous, who)

    detail = _detail(client, P_PUBLISHED_DRAFT)
    drafts = client.get("/api/v1/records?draft=true").json()["items"]

    assert (detail["metadata"]["kind"], detail["metadata"]["draft"]) == (
        "published",
        True,
    )
    assert detail["approval"]["state"] == "draft"
    assert [item["adr_uuid"] for item in drafts] == [str(P_PUBLISHED_DRAFT)]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_freshness_is_internal_at_the_published_level(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the published level learns nothing about P's source."""
    detail = _detail(_as(anonymous, who), P_PUB)

    assert detail["freshness"] is None


def test_reader_sees_the_freshness(anonymous: TestClient) -> None:
    """Ensure a reader of P gets its source's freshness (control)."""
    freshness = _detail(_as(anonymous, "admin"), P_PUB)["freshness"]

    assert (freshness["last_status"], freshness["intake"]) == (
        "failed",
        ["poll"],
    )


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_source_location_is_internal_at_the_published_level(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the provenance keeps its labels, but not the source URL."""
    provenance = _detail(_as(anonymous, who), P_PUB)["provenance"]

    assert provenance["source_url"] is None
    assert [
        provenance[key] for key in ("source_id", "project", "path", "ref")
    ] == ["opensrc", "platform", "doc/decisions/2024-01-01-a.md", "local"]


def test_reader_sees_the_source_location(anonymous: TestClient) -> None:
    """Ensure a reader of P gets the source URL (control)."""
    provenance = _detail(_as(anonymous, "admin"), P_PUB)["provenance"]

    assert provenance["source_url"] == P_SOURCE_URL
