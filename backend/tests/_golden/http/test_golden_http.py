"""
Golden tests of the HTTP boundary.

Each test freezes the complete response (status, selected headers and
JSON body) of one route against ``data/<name>.json``, with timestamps,
random UUIDs and temporary paths replaced (see
:mod:`tests.golden.http.golden`). They pin today's payloads so that a
schema or service refactor which changes any of them fails.
Regenerate deliberately with ``GOLDEN_UPDATE=1``.

The world is that of the access tests: A (``test``), B (``second``)
and the public P (``open``); the client is an ``admin`` unless noted.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.main import create_app
from app.storage.postgres.store import PostgresStoreProvider
from tests._golden.http.golden import check
from tests.routers.access.public.support import P_DRAFT, P_ENTRY, P_PUB, P
from tests.routers.access.support import (
    A_ENTRY,
    A_PUB,
    B_DRAFT,
    B_ENTRY,
    B_PUB,
    B_TARGET,
    UNKNOWN,
    B,
    entry_path,
)
from tests.routers.approval.support import (
    adr_text,
    as_user,
    candidate,
    decide,
    push,
)
from tests.routers.conftest import adr, record_path, seed

_HEADERS = ("location", "www-authenticate", "content-type")
NEW_ADR = uuid.UUID("f0f0f0f0-0000-4000-8000-000000000001")


def snap(name: str, response: Response, status: int | None = None) -> None:
    """
    Compare a response with its golden file.

    :param name: Golden file stem.
    :param response: The response.
    :param status: Expected status code.
    """
    if status is not None:
        assert response.status_code == status, response.text
    headers = {
        key: response.headers[key]
        for key in _HEADERS
        if key in response.headers
    }
    body: Any = (
        response.json()
        if response.headers.get("content-type", "").startswith(
            "application/json"
        )
        else response.text
    )
    check(
        name, {"status": response.status_code, "headers": headers, "body": body}
    )


def _anonymous(client: TestClient) -> TestClient:
    """Drop the session cookie."""
    client.cookies.clear()
    return client


# -- records list -----------------------------------------------------------

LIST_QUERIES = {
    "default": "",
    "text": "q=Open",
    "text_no_hit": "q=zzzznothing",
    "namespace_a": "namespace=test",
    "namespaces_two": "namespace=test&namespace=open",
    "source": "source=remote",
    "project": "project=platform",
    "state_candidate": "state=candidate",
    "state_published": "state=published",
    "needs_approval": "needs_approval=true",
    "type_erratum": "record_type=erratum",
    "type_all": "record_type=all",
    "draft_only": "draft=true",
    "no_drafts": "draft=false",
    "sort_title": "sort=title",
    "page_2": "page=2&page_size=2",
    "page_beyond": "page=9&page_size=5",
}


@pytest.mark.parametrize("name", list(LIST_QUERIES))
def test_records_list(world: TestClient, name: str) -> None:
    """Pin the search page for each filter."""
    response = world.get(f"/api/v1/records?{LIST_QUERIES[name]}")
    snap(f"records_list_{name}", response)


def test_records_list_anonymous(world: TestClient) -> None:
    """Pin what an anonymous caller sees in the list."""
    snap("records_list_anonymous", _anonymous(world).get("/api/v1/records"))


def test_records_list_reader_of_a(world: TestClient) -> None:
    """Pin the list of a caller who reads A and sees P published."""
    as_user(world, sub="reader", roles=("reader-a",))
    snap("records_list_reader_a", world.get("/api/v1/records"))


def test_records_list_bad_params(world: TestClient) -> None:
    """Pin the validation error of an invalid page size."""
    snap(
        "records_list_bad_page_size",
        world.get("/api/v1/records?page_size=0"),
        422,
    )
    snap(
        "records_list_bad_state",
        world.get("/api/v1/records?state=nonsense"),
        422,
    )


# -- facets -----------------------------------------------------------------


def test_facets(world: TestClient) -> None:
    """Pin the facets of the admin and of an anonymous caller."""
    snap("facets_admin", world.get("/api/v1/facets"))
    as_user(world, sub="reader", roles=("reader-a",))
    snap("facets_reader_a", world.get("/api/v1/facets"))
    snap("facets_anonymous", _anonymous(world).get("/api/v1/facets"))


# -- record detail, candidate view ---------------------------------------------


def test_record_detail_admin(world: TestClient) -> None:
    """Pin the detail of records in A, B and P as the admin."""
    snap("detail_a_pub", world.get(record_path(A_PUB)))
    snap("detail_b_pub", world.get(record_path(B_PUB, namespace=B)))
    snap("detail_p_pub", world.get(record_path(P_PUB, namespace=P)))
    snap("detail_b_draft", world.get(record_path(B_DRAFT, namespace=B)))
    snap("detail_p_draft", world.get(record_path(P_DRAFT, namespace=P)))


def test_candidate_view(world: TestClient) -> None:
    """Pin the candidate view of a published record and of a draft."""
    snap(
        "candidate_b_feature",
        world.get(record_path(B_PUB, "feature", namespace=B)),
    )
    snap(
        "candidate_p_feature",
        world.get(record_path(P_PUB, "feature", namespace=P)),
    )
    snap(
        "candidate_b_draft",
        world.get(record_path(B_DRAFT, "draft", namespace=B)),
    )


def test_record_detail_public_anonymous(world: TestClient) -> None:
    """Pin the published-level view of P and of its linkers."""
    _anonymous(world)
    snap("detail_p_pub_anonymous", world.get(record_path(P_PUB, namespace=P)))


def test_record_detail_reader_of_a(world: TestClient) -> None:
    """Pin A's detail with placeholders for links into B."""
    as_user(world, sub="reader", roles=("reader-a",))
    snap("detail_a_pub_reader_a", world.get(record_path(A_PUB)))


# -- errors -----------------------------------------------------------------


def test_error_payloads(world: TestClient) -> None:
    """Pin 404 (unknown and hidden alike), 401 and 403 payloads."""
    as_user(world, sub="reader", roles=("reader-a",))
    snap("error_404_unknown", world.get(record_path(UNKNOWN)), 404)
    snap(
        "error_404_hidden_record",
        world.get(record_path(B_PUB, namespace=B)),
        404,
    )
    snap(
        "error_404_unknown_namespace",
        world.get(record_path(UNKNOWN, namespace="nowhere")),
        404,
    )
    snap(
        "error_404_hidden_candidate",
        world.get(record_path(P_PUB, "feature", namespace=P)),
        404,
    )
    snap(
        "error_403_diff",
        world.get(f"{record_path(P_PUB, namespace=P)}/diff"),
        403,
    )
    snap(
        "error_decision_reader_of_other_namespace",
        world.post(
            f"{record_path(P_PUB, namespace=P)}/decisions",
            json={"action": "accepted"},
        ),
    )
    snap(
        "error_403_not_indexed", _nobody(world).get("/api/v1/not-indexed"), 403
    )
    _anonymous(world)
    snap(
        "error_401_diff",
        world.get(f"{record_path(P_PUB, namespace=P)}/diff"),
        401,
    )
    snap("error_401_not_indexed", world.get("/api/v1/not-indexed"), 401)
    snap("error_401_sources", world.get("/api/v1/sources"), 401)
    snap(
        "error_401_decision",
        world.post(
            f"{record_path(P_PUB, namespace=P)}/decisions",
            json={"action": "accepted"},
        ),
        401,
    )
    snap(
        "error_401_poll_request",
        world.post("/api/v1/ns/test/sources/jobs", json={}),
        401,
    )


def _nobody(client: TestClient) -> TestClient:
    """Sign in without any grant."""
    as_user(client, sub="nobody", roles=("nobody",))
    return client


def test_error_bad_uuid(world: TestClient) -> None:
    """Pin the validation payload of a malformed record id."""
    snap(
        "error_422_bad_uuid",
        world.get("/api/v1/ns/test/records/not-a-uuid"),
        422,
    )


# -- diff -------------------------------------------------------------------


def test_diff(world: TestClient, provider: PostgresStoreProvider) -> None:
    """Pin a diff with and without a prior revision."""
    snap("diff_no_prior", world.get(f"{record_path(A_PUB)}/diff"))
    with provider.lock_registration("central") as store:
        seed(
            store,
            content=adr(
                A_PUB,
                title="Alpha, revised",
                body="Changed body.",
                extra=f"updates: [{B}:{B_TARGET}]\n",
            ),
        )
    snap("diff_revised", world.get(f"{record_path(A_PUB)}/diff"))
    snap(
        "diff_candidate",
        world.get(f"{record_path(B_PUB, namespace=B)}/diff?ref=feature"),
    )
    snap(
        "error_404_diff_unknown_revision",
        world.get(f"{record_path(A_PUB)}/diff?from=sha256-v1:nope"),
        404,
    )
    snap(
        "error_404_diff_unknown_record",
        world.get(f"{record_path(UNKNOWN)}/diff"),
        404,
    )


# -- candidates intake and decisions ----------------------------------------


def test_put_and_post_candidates(world: TestClient) -> None:
    """Pin the intake responses: create, repeat, update, refusals."""
    body = candidate(NEW_ADR)
    snap("candidates_put_created", push(world, body), 201)
    snap("candidates_put_repeat", push(world, body), 200)
    snap(
        "candidates_post_updated",
        push(
            world,
            candidate(NEW_ADR, content=adr_text(NEW_ADR, body="Edited.")),
            method="PUT",
        ),
        200,
    )
    snap("candidates_post_existing", push(world, body, method="POST"))
    snap(
        "candidates_other_ref",
        push(world, candidate(NEW_ADR, ref="feature/other")),
        201,
    )
    snap("error_401_candidates_no_token", push(world, body, token=None), 401)
    snap(
        "error_401_candidates_bad_token",
        push(world, body, token="wrong"),
        401,
    )
    snap(
        "error_422_candidates_missing_field",
        push(world, candidate(NEW_ADR, project=None)),
        422,
    )
    snap(
        "error_candidates_uuid_mismatch",
        push(
            world,
            candidate(
                NEW_ADR, content=adr_text(uuid.UUID(int=0xF0F0F0F0 << 96 | 2))
            ),
        ),
    )
    snap(
        "error_candidates_unknown_source",
        push(world, candidate(NEW_ADR, source_id="nope")),
    )


def test_decisions(world: TestClient) -> None:
    """Pin the decision payloads and the detail afterwards."""
    pushed = push(world, candidate(NEW_ADR)).json()
    snap(
        "decision_before_detail",
        world.get(record_path(NEW_ADR)),
    )
    as_user(world, sub="rita", roles=("reader-a", "adr-reviewer"))
    snap(
        "decision_accepted",
        decide(
            world,
            str(NEW_ADR),
            comment="Looks right.",
            expected_digest=pushed["digest"],
        ),
        201,
    )
    snap("decision_after_detail", world.get(record_path(NEW_ADR)))
    snap("error_decision_already", decide(world, str(NEW_ADR), "rejected"))
    snap(
        "error_decision_unknown",
        decide(world, str(UNKNOWN)),
        404,
    )
    snap(
        "error_decision_bad_action",
        decide(world, str(NEW_ADR), "maybe"),
        422,
    )
    as_user(world, sub="reader", roles=("reader-a",))
    snap("error_decision_not_reviewer", decide(world, str(NEW_ADR)))


# -- sources and poll jobs --------------------------------------------------


def test_sources(world: TestClient) -> None:
    """Pin the registrations list for the admin and a reader of B."""
    snap("sources_admin", world.get("/api/v1/sources"))
    as_user(world, sub="rb", roles=("reader-b",))
    snap("sources_reader_b", world.get("/api/v1/sources"))
    as_user(world, sub="reader", roles=("reader-a",))
    snap("sources_reader_a", world.get("/api/v1/sources"))


def test_poll_jobs(world: TestClient) -> None:
    """Pin job creation, reading, runners and refusals."""
    created = world.post("/api/v1/ns/test/sources/jobs", json={})
    snap("poll_job_created", created, 202)
    location = created.headers["location"]
    snap("poll_job_read", world.get(location))
    snap(
        "poll_job_single_source",
        world.post(
            "/api/v1/ns/test/sources/jobs", json={"source_id": "central"}
        ),
        202,
    )
    snap("poll_runners", world.get("/api/v1/sources/runners"))
    snap(
        "error_poll_job_unknown_source",
        world.post("/api/v1/ns/test/sources/jobs", json={"source_id": "x"}),
    )
    snap(
        "error_poll_job_unknown_job",
        world.get(f"/api/v1/ns/test/sources/jobs/{uuid.UUID(int=7)}"),
        404,
    )
    snap(
        "error_poll_job_unknown_namespace",
        world.post("/api/v1/ns/nowhere/sources/jobs", json={}),
        404,
    )
    as_user(world, sub="reader", roles=("reader-a",))
    snap(
        "error_poll_job_reader_cannot_request",
        world.post("/api/v1/ns/test/sources/jobs", json={}),
    )


# -- not indexed --------------------------------------------------------------


def test_not_indexed(world: TestClient) -> None:
    """Pin the list, its filters and the entry route."""
    snap("not_indexed_list", world.get("/api/v1/not-indexed"))
    snap(
        "not_indexed_list_filtered",
        world.get("/api/v1/not-indexed?namespace=open&reason=duplicate_uuid"),
    )
    snap(
        "not_indexed_list_origin_push",
        world.get("/api/v1/not-indexed?origin=push"),
    )
    snap("not_indexed_entry_a", world.get(entry_path(A_ENTRY)))
    snap("not_indexed_entry_b", world.get(entry_path(B_ENTRY)))
    snap("not_indexed_entry_p", world.get(entry_path(P_ENTRY)))
    as_user(world, sub="reader", roles=("reader-a",))
    snap("not_indexed_list_reader_a", world.get("/api/v1/not-indexed"))
    snap(
        "error_404_not_indexed_hidden_entry",
        world.get(entry_path(B_ENTRY)),
        404,
    )
    snap(
        "error_404_not_indexed_unknown_entry",
        world.get(
            "/api/v1/not-indexed/entry?source_id=central&project=x&path=y&ref=z"
        ),
        404,
    )
    snap(
        "error_422_not_indexed_entry_params",
        world.get("/api/v1/not-indexed/entry?source_id=central"),
        422,
    )


# -- /me ----------------------------------------------------------------------


def test_me(world: TestClient) -> None:
    """Pin the caller description for each kind of caller."""
    snap("me_admin", world.get("/api/v1/me"))
    as_user(world, sub="rita", roles=("reader-a", "adr-reviewer"))
    snap("me_reviewer", world.get("/api/v1/me"))
    as_user(world, sub="rb", roles=("reader-b", "operator-a"))
    snap("me_reader_b_operator_a", world.get("/api/v1/me"))
    _nobody(world)
    snap("me_nobody", world.get("/api/v1/me"))
    snap("me_anonymous", _anonymous(world).get("/api/v1/me"))


# -- public namespace, anonymous ---------------------------------------------


def test_public_anonymous(world: TestClient) -> None:
    """Pin everything an anonymous caller can reach in the public namespace."""
    _anonymous(world)
    snap("anon_records_p", world.get("/api/v1/records?namespace=open"))
    snap("anon_records_all", world.get("/api/v1/records?record_type=all"))
    snap("anon_p_draft_404", world.get(record_path(P_DRAFT, namespace=P)), 404)
    snap(
        "anon_p_candidate_404",
        world.get(record_path(P_PUB, "feature", namespace=P)),
        404,
    )
    snap("anon_private_404", world.get(record_path(A_PUB)), 404)


# -- OpenAPI ------------------------------------------------------------------


def test_openapi_surface(router_settings: Any) -> None:
    """Pin the paths, methods and component schema names of the API."""
    spec = create_app(router_settings).openapi()
    paths = {
        path: sorted(m for m in methods if m != "parameters")
        for path, methods in spec["paths"].items()
    }
    check(
        "openapi_surface",
        {
            "paths": dict(sorted(paths.items())),
            "schemas": sorted(spec["components"]["schemas"]),
        },
    )
