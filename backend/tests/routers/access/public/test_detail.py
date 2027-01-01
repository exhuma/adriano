"""
The record detail of a public space at the published level.

Each test stores what it needs in P on top of the shared data
(:mod:`tests.routers.access.public.support`), with the hidden parts
carrying :data:`~tests.routers.access.public.support.P_HIDDEN`. A
caller who sees P at the published level gets published rows only:
siblings and errata without candidates, no competing candidate, a
divergence that names no candidate row, inbound links from published
rows of P like any visible link, placeholders for linkers in A and B
that name neither space, published drafts marked as drafts, and no
freshness or source location. A reader of P (``manager``) is the control.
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
    A_TO_P,
    A_TO_P_TITLE,
    P_HIDDEN,
    P_PUB,
    P_SOURCE_URL,
    P,
    link_to_p,
    private_leaks,
)
from tests.routers.access.support import (
    A_PUB,
    B_TARGET,
    A,
    B,
    accept_published,
)
from tests.routers.approval.support import as_user
from tests.routers.conftest import (
    adr,
    erratum,
    get_detail,
    record_path,
    seed,
)
from tests.storage.conftest import new_decision

P_ERRATUM = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000e1")
P_PROPOSED_ERRATUM = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000e2")
P_DIVERGED = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000d1")
P_LINKER = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000a1")
P_PUBLISHED_DRAFT = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000f1")
P_TO_B = uuid.UUID("d0d0d0d0-0000-4000-8000-0000000000b1")


def _as(client: TestClient, who: str) -> TestClient:
    """
    Make the anonymous client ``nobody``, ``manager`` or keep it.

    :param client: The anonymous client.
    :param who: ``anonymous``, ``nobody`` or ``manager``.
    :returns: The client.
    """
    if who != "anonymous":
        as_user(client, sub=who, roles=(who,))
    return client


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
    with provider.unit_of_work() as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/errata/2024-01-02-e.md",
            content=erratum(P_ERRATUM, P_PUB, title="Published erratum"),
        )
        accept_published(store, AdrId(P, P_ERRATUM))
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

    detail = get_detail(client, P_PUB, space=P)

    assert detail["siblings"] == []
    assert [
        (e["adr_uuid"], e["kind"], e["approval_state"])
        for e in detail["errata"]
    ] == [(str(P_ERRATUM), "published", "accepted")]
    summary = detail["errata_summary"]
    assert (summary["verified"], summary["proposed"]) == (1, 0)
    assert detail["approval"]["competing_candidates"] == []
    assert private_leaks(client.get(record_path(P_PUB, space=P))) == []


def test_reader_sees_the_candidate_rows(with_errata: TestClient) -> None:
    """Ensure a reader of P gets the candidates (control)."""
    detail = get_detail(_as(with_errata, "manager"), P_PUB, space=P)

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
    "space": P,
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
    with provider.unit_of_work() as store:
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


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_level_learns_nothing_of_an_accepted_proposal(
    diverged: TestClient, who: str
) -> None:
    """Ensure neither the divergence nor the state tells of the proposal."""
    client = _as(diverged, who)

    approval = get_detail(client, P_DIVERGED, space=P)["approval"]

    assert (approval["state"], approval["divergence"]) == ("pending", None)


def test_a_reader_learns_what_was_accepted_instead(
    diverged: TestClient,
) -> None:
    """Ensure a reader sees the divergence and its candidate row."""
    client = _as(diverged, "manager")

    approval = get_detail(client, P_DIVERGED, space=P)["approval"]

    assert approval["state"] == "changed_since_acceptance"
    assert approval["divergence"]["kind"] == "published_not_accepted"
    assert approval["divergence"]["other_rows"] == [DIVERGED_CANDIDATE]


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
    with provider.unit_of_work() as store:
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
        if link["source_space"] == P
    ]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_linker_is_a_visible_link(
    linked: TestClient, who: str
) -> None:
    """Ensure a linker seen at the published level is no placeholder."""
    detail = get_detail(_as(linked, who), P_PUB, space=P)

    assert _from_open(detail) == [
        ("updated_by", str(P_LINKER), "Open linker", False)
    ]


def test_linker_of_a_public_space_is_visible_to_a_reader_of_a(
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

    A record of B updates P's record and a record of A obsoletes it
    (:func:`~tests.routers.access.public.support.link_to_p`); a record
    of P updates B's :data:`B_TARGET`.

    :param anonymous: The anonymous client.
    :param provider: Store provider.
    :returns: The client.
    """
    link_to_p(provider)
    with provider.unit_of_work() as store:
        seed(
            store,
            source_id="opensrc",
            path="doc/decisions/across.md",
            content=adr(
                P_TO_B,
                title="Open to B",
                extra=f"updates: [{B}:{B_TARGET}]\n",
            ),
        )
    return anonymous


def _unnamed(link_type: str) -> dict[str, Any]:
    """
    Build an inbound placeholder that names no space.

    :param link_type: ``updated_by`` or ``obsoleted_by``.
    :returns: The placeholder as the API renders it.
    """
    return {
        "link_type": link_type,
        "source_space": None,
        "source_uuid": None,
        "source_title": None,
        "draft": False,
        "restricted": True,
    }


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_published_level_names_no_linker_space(
    linked_privately: TestClient, who: str
) -> None:
    """Ensure linkers in A and B are listed, without naming their space."""
    client = _as(linked_privately, who)

    response = client.get(record_path(P_PUB, space=P))

    assert response.status_code == 200, response.text
    detail = response.json()
    assert (detail["status"], detail["inbound_links"]) == (
        "active",
        [_unnamed("obsoleted_by"), _unnamed("updated_by")],
    )
    assert private_leaks(response) == []


def test_reader_of_a_gets_no_space_of_b_at_the_published_level(
    linked_privately: TestClient,
) -> None:
    """Ensure the reader of A sees A's linker, and B's names nothing."""
    as_user(linked_privately, sub="reader", roles=("reader-a",))

    detail = get_detail(linked_privately, P_PUB, space=P)

    assert detail["inbound_links"] == [
        {
            "link_type": "obsoleted_by",
            "source_space": A,
            "source_uuid": str(A_TO_P),
            "source_title": A_TO_P_TITLE,
            "draft": False,
            "restricted": False,
        },
        _unnamed("updated_by"),
    ]


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_outbound_placeholder_keeps_the_target_space(
    linked_privately: TestClient, who: str
) -> None:
    """Ensure a link into B names B, as P's document does."""
    client = _as(linked_privately, who)

    response = client.get(record_path(P_TO_B, space=P))

    assert response.status_code == 200, response.text
    assert response.json()["outbound_links"] == [
        {
            "link_type": "updates",
            "target_space": B,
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
    with provider.unit_of_work() as store:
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

    detail = get_detail(client, P_PUBLISHED_DRAFT, space=P)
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
    detail = get_detail(_as(anonymous, who), P_PUB, space=P)

    assert detail["freshness"] is None


def test_reader_sees_the_freshness(anonymous: TestClient) -> None:
    """Ensure a reader of P gets its source's freshness (control)."""
    client = _as(anonymous, "manager")

    freshness = get_detail(client, P_PUB, space=P)["freshness"]

    assert freshness["last_status"] == "failed"


@pytest.mark.parametrize("who", ["anonymous", "nobody"])
def test_source_location_is_internal_at_the_published_level(
    anonymous: TestClient, who: str
) -> None:
    """Ensure the provenance keeps its labels, but not the source URL."""
    client = _as(anonymous, who)

    provenance = get_detail(client, P_PUB, space=P)["provenance"]

    assert provenance["source_url"] is None
    assert [
        provenance[key] for key in ("source", "project", "path", "ref")
    ] == ["opensrc", "platform", "doc/decisions/2024-01-01-a.md", "local"]


def test_reader_sees_the_source_location(anonymous: TestClient) -> None:
    """Ensure a reader of P gets the source URL (control)."""
    client = _as(anonymous, "manager")

    provenance = get_detail(client, P_PUB, space=P)["provenance"]

    assert provenance["source_url"] == P_SOURCE_URL
