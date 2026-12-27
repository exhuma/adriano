"""
Tests for CI push intake (``PUT``/``POST /api/v1/candidates``).

Real HTTP through the app against the test database, with the push tokens
of :func:`tests.routers.approval.support.token_of`.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.domain.identity import AdrId
from app.services import intake
from app.services.ingest import IncomingDocument, PreparedDocument
from app.storage.port import RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.approval.support import (
    CENTRAL_TOKEN,
    adr_text,
    candidate,
    push,
)
from tests.routers.conftest import get_detail, record_path, seed
from tests.storage.conftest import EVERYTHING

ADR = uuid.UUID("0b0c2f4e-1111-4a4a-9a9a-000000000001")


def _revision_count(engine: Engine) -> int:
    """Count stored snapshots."""
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM revision")).one()[
            0
        ]


def test_put_creates_then_is_idempotent(
    client: TestClient, clean_engine: Engine
) -> None:
    """Ensure PUT creates once and an identical PUT changes nothing."""
    first = push(client, candidate(ADR, author="ann@example.com"))
    revisions = _revision_count(clean_engine)
    second = push(client, candidate(ADR, author="ann@example.com"))

    assert first.status_code == 201
    body = first.json()
    assert body["created"] is True
    assert body["updated"] is False
    assert body["deduplicated"] is False
    assert body["digest"].startswith("sha256-v1:")
    assert (body["space"], body["adr_uuid"]) == ("test", str(ADR))
    assert body["catalog_path"] == (
        f"/spaces/test/records/{ADR}/candidates/feature/catalog"
    )
    assert second.status_code == 200
    assert second.json() == {**body, "created": False}
    assert _revision_count(clean_engine) == revisions
    detail = get_detail(client, body["adr_uuid"])
    assert detail["metadata"]["kind"] == "candidate"
    assert detail["metadata"]["digest"] == body["digest"]
    assert detail["metadata"]["previous_digest"] is None
    assert detail["provenance"]["ref"] == "feature/catalog"
    assert detail["provenance"]["path"].endswith("2024-03-01-use-a-catalog.md")


def test_put_replace_updates_digest_and_keeps_previous(
    client: TestClient,
) -> None:
    """Ensure PUT with changed content replaces the candidate in place."""
    first = push(client, candidate(ADR)).json()

    changed = push(client, candidate(ADR, content=adr_text(ADR, body="New.")))

    assert changed.status_code == 200
    assert changed.json()["updated"] is True
    assert changed.json()["adr_uuid"] == first["adr_uuid"]
    assert changed.json()["digest"] != first["digest"]
    detail = get_detail(client, first["adr_uuid"])
    assert detail["metadata"]["previous_digest"] == first["digest"]


def test_client_digest_is_refused(client: TestClient) -> None:
    """Ensure a client-supplied digest is an unexpected field (422)."""
    response = push(client, candidate(ADR, digest="sha256-v1:" + "0" * 64))

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
    assert response.json()["errors"][0]["loc"] == ["digest"]


def test_post_conflicts_when_candidate_exists(client: TestClient) -> None:
    """Ensure POST creates once and answers 409 afterwards."""
    created = push(client, candidate(ADR), method="POST")
    again = push(client, candidate(ADR), method="POST")
    other_ref = push(client, candidate(ADR, ref="feature/b"), method="POST")

    assert created.status_code == 201
    assert again.status_code == 409
    assert again.json()["code"] == "candidate_exists"
    assert "PUT" in again.json()["hint"]
    assert other_ref.status_code == 201


def test_uuid_mismatch_is_422(client: TestClient) -> None:
    """Ensure the document UUID must equal adr_uuid."""
    other = uuid.uuid4()

    response = push(client, candidate(ADR, content=adr_text(other)))

    assert response.status_code == 422
    assert response.json()["code"] == "uuid_mismatch"
    assert str(other) in response.json()["detail"]


@pytest.mark.parametrize(
    ("content", "issue"),
    [
        ("# No frontmatter\n", "missing_frontmatter"),
        ("---\nuuid: [unclosed\n---\nBody\n", "bad_yaml"),
        ("---\ntitle: No uuid\n---\nBody\n", "missing_uuid"),
        ("---\nuuid: not-a-uuid\n---\nBody\n", "bad_uuid"),
    ],
)
def test_invalid_document_lists_issues(
    client: TestClient, content: str, issue: str
) -> None:
    """Ensure unusable documents are refused with their issue list."""
    response = push(client, candidate(ADR, content=content))

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_document"
    assert issue in {item["code"] for item in body["issues"]}
    assert body["hint"]


def test_lone_surrogate_is_bad_encoding(client: TestClient) -> None:
    """Ensure content that is not encodable as UTF-8 is refused."""
    # Written by hand: json.dumps cannot emit a lone surrogate escape.
    raw = (
        '{"project": "platform", '
        f'"adr_uuid": "{ADR}", "ref": "feature/x", '
        '"content": "---\\nuuid: x\\n---\\n\\ud800"}'
    )

    response = client.put(
        "/api/v1/candidates",
        content=raw,
        headers={
            "Authorization": f"Bearer {CENTRAL_TOKEN}",
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "bad_encoding"


def test_oversized_content_is_413(client: TestClient) -> None:
    """Ensure content over 1 MiB is refused."""
    big = adr_text(ADR, body="x" * (1024 * 1024))

    response = push(client, candidate(ADR, content=big))

    assert response.status_code == 413
    assert response.json()["code"] == "content_too_large"


def test_out_of_scope_project_is_403(client: TestClient) -> None:
    """Ensure a project the source does not read is refused."""
    response = push(client, candidate(ADR, project="elsewhere"))

    assert response.status_code == 403
    assert response.json()["code"] == "project_out_of_scope"


@pytest.mark.parametrize(
    ("token", "code"),
    [(None, "not_authenticated"), ("wrong-token", "invalid_push_token")],
)
def test_bad_tokens_are_401(
    client: TestClient, token: str | None, code: str
) -> None:
    """Ensure nobody pushes without a token of a source."""
    response = push(client, candidate(ADR), token=token)

    assert response.status_code == 401
    assert response.json()["code"] == code
    assert response.headers["WWW-Authenticate"].startswith("Bearer")


def test_invalid_body_with_bad_token_is_401(client: TestClient) -> None:
    """Ensure a bad token is refused before the body is validated."""
    response = push(client, {"nonsense": True}, token="wrong-token")

    assert response.status_code == 401


def test_session_cookie_is_refused_as_push_token(client: TestClient) -> None:
    """Ensure a user session (cookie value) cannot push candidates."""
    cookie = client.cookies["__Host-adriano-session"]

    response = push(client, candidate(ADR), token=cookie)

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_push_token"


def test_session_alone_cannot_push(client: TestClient) -> None:
    """Ensure intake ignores the session cookie (push token required)."""
    response = push(client, candidate(ADR), token=None)

    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"


@pytest.mark.parametrize("method", ["PUT", "POST"])
def test_push_is_exempt_from_csrf(client: TestClient, method: str) -> None:
    """Ensure CI pushes need no CSRF header, even next to a cookie."""
    client.event_hooks = {"request": [], "response": []}

    response = push(client, candidate(ADR), method=method)

    assert response.request.headers.get("X-CSRF-Protection") is None
    assert response.status_code in (200, 201)


@pytest.mark.parametrize("ref", ["local", "refs/heads/local"])
def test_published_ref_is_refused(client: TestClient, ref: str) -> None:
    """Ensure pushes to the published ref are refused."""
    response = push(client, candidate(ADR, ref=ref))

    assert response.status_code == 422
    assert response.json()["code"] == "published_ref_not_allowed"


def test_candidate_never_overwrites_published(
    client: TestClient, provider: PostgresStoreProvider
) -> None:
    """Ensure a candidate with a published row's UUID/path is separate."""
    path = "doc/decisions/2024-03-01-use-a-catalog.md"
    published_bytes = adr_text(ADR, body="Published text.").encode()
    with provider.unit_of_work() as store:
        published_id = seed(store, path=path, content=published_bytes)

    response = push(client, candidate(ADR, path=path))

    assert response.status_code == 201
    assert response.json()["adr_uuid"] == str(published_id)
    with provider.unit_of_work() as store:
        published = store.get_published(
            AdrId("test", published_id), visibility=EVERYTHING
        )
        assert published is not None
        siblings = store.list_records(published.id, visibility=EVERYTHING)
    assert published.kind is RecordState.PUBLISHED
    assert "Published text." in published.rendered_html
    assert {s.kind for s in siblings} == {
        RecordState.PUBLISHED,
        RecordState.CANDIDATE,
    }


def test_delivery_id_is_deduplicated(client: TestClient) -> None:
    """Ensure a repeated delivery id returns the earlier result."""
    first = push(client, candidate(ADR, delivery_id="ci-1"))
    changed = adr_text(ADR, body="Changed in a retry.")

    again = push(client, candidate(ADR, content=changed, delivery_id="ci-1"))

    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json()["deduplicated"] is True
    assert again.json()["digest"] == first.json()["digest"]
    record = client.get(record_path(first.json()["adr_uuid"]))
    assert record.json()["metadata"]["digest"] == first.json()["digest"]


@pytest.mark.parametrize(
    "field", ["project", "ref", "content", "path", "delivery_id", "author"]
)
def test_nul_in_the_body_is_refused(client: TestClient, field: str) -> None:
    """Ensure a text the database cannot hold answers 422."""
    refused = push(client, candidate(ADR, **{field: "a\0b.md"}))

    assert (refused.status_code, refused.json()["code"]) == (
        422,
        "invalid_request",
    )
    assert [error["loc"] for error in refused.json()["errors"]] == [[field]]


def test_source_removed_during_a_push(
    client: TestClient, clean_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure the token is refused when its source is gone meanwhile."""
    real = intake.prepare_document

    def remove_source(document: IncomingDocument) -> PreparedDocument:
        with clean_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM purveyor_source WHERE id = :id"),
                {"id": document.source_id},
            )
        return real(document)

    monkeypatch.setattr(intake, "prepare_document", remove_source)

    refused = push(client, candidate(ADR))

    assert (refused.status_code, refused.json()["code"]) == (
        401,
        "invalid_push_token",
    )
