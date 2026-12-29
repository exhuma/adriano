"""
Fixtures for the read-API router tests (real HTTP against real Postgres).

Each test gets an emptied database with the spaces of the :func:`spaces`
fixture. Tests seed records directly through the storage port
(:func:`app.services.ingest.ingest_document`) or deliver files as a
runner (:mod:`tests.support.runner`), then exercise the HTTP routes.

The ``client`` is signed in with the role ``manager``, which reads and
manages every space and reviews in none; tests sign in again
(:func:`tests.auth_helpers.sign_in`) or drop the cookie to check
authentication and permissions.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.main import create_app
from app.services.ingest import (
    IncomingDocument,
    ingest_document,
    prepare_document,
)
from app.storage.port import CatalogStore, RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.auth_helpers import https_client, sign_in
from tests.storage.conftest import (  # noqa: F401
    SPACES,
    migrated_engine,
    truncate_all,
)
from tests.support.catalog import SpaceSpec, add_spaces
from tests.support.catalog import source_id as id_of

#: What the linked roles of these tests may do in every space.
ROLES = {
    "manager": ("manage",),
    "adr-reader": ("read",),
    "adr-reviewer": ("review",),
}


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name the spaces that exist when a test starts.

    :returns: The space ``test`` with the sources ``central`` and
        ``other``; packages of tests override it.
    """
    sources = ("central", "other")
    return (SpaceSpec(slug="test", sources=sources, roles=ROLES),)


@pytest.fixture
def clean_engine(
    migrated_engine: Engine,  # noqa: F811
    spaces: tuple[SpaceSpec, ...],
) -> Engine:
    """
    Provide the migrated engine with nothing but the spaces of the test.

    :param migrated_engine: Session-wide migrated engine.
    :param spaces: The spaces.
    :returns: The same engine.
    """
    with migrated_engine.begin() as connection:
        truncate_all(connection)
    add_spaces(migrated_engine, *spaces)
    return migrated_engine


@pytest.fixture
def client(
    test_settings: Settings, clean_engine: Engine
) -> Iterator[TestClient]:
    """
    Build a test client that is signed in as a manager.

    :param test_settings: Settings pointed at the test database.
    :param clean_engine: The database with the spaces of the test.
    :returns: The client.
    """
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    with https_client(app) as test_client:
        sign_in(test_client, roles=["manager"])
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def provider(clean_engine: Engine) -> PostgresStoreProvider:
    """
    Build a store provider bound to the same truncated database.

    :param clean_engine: Truncated, migrated engine.
    :returns: The provider.
    """
    return PostgresStoreProvider(sessionmaker(clean_engine))


def record_path(
    adr_uuid: uuid.UUID | str,
    ref: str | None = None,
    space: str = "test",
) -> str:
    """
    Build the API path of a record, or of one of its candidates.

    :param adr_uuid: The ADR's UUID.
    :param ref: Candidate ref; default: the published record.
    :param space: Space of the record.
    :returns: The path (without the ``/api/v1`` prefix of the app).
    """
    tail = "" if ref is None else f"/candidates/{ref}"
    return f"/api/v1/spaces/{space}/records/{adr_uuid}{tail}"


def get_detail(
    client: TestClient,
    adr_uuid: uuid.UUID | str,
    ref: str | None = None,
    space: str = "test",
) -> Any:
    """
    Read a record's detail page (a candidate when *ref* is given).

    :param client: Test client.
    :param adr_uuid: The ADR's UUID.
    :param ref: Candidate ref.
    :param space: Space of the record.
    :returns: The JSON body.
    """
    response = client.get(record_path(adr_uuid, ref, space))
    assert response.status_code == 200, response.text
    return response.json()


def seed(
    store: CatalogStore,
    *,
    source_id: str = "central",
    project: str = "platform",
    path: str = "doc/decisions/2024-01-01-a.md",
    ref: str = "local",
    content: bytes,
    kind: RecordState = RecordState.PUBLISHED,
) -> uuid.UUID:
    """
    Ingest one document straight through the shared ingest path.

    :param store: Store in the caller's (locked) unit of work.
    :param source_id: Name of the source; the document gets its
        space (:data:`tests.storage.conftest.SPACES`).
    :param project: Owning project path.
    :param path: File path inside the project.
    :param ref: Branch/ref.
    :param content: Raw file bytes.
    :param kind: Published or candidate.
    :returns: The stored ADR UUID (with *ref*, a candidate's key).
    """
    document = IncomingDocument(
        source_id=id_of(source_id),
        space=SPACES[source_id],
        project=project,
        path=path,
        ref=ref,
        read=lambda: content,
        change_token="1:1",
    )
    prepared = prepare_document(document)
    result = ingest_document(store, prepared, kind)
    return result.adr_uuid


def adr(
    adr_uuid: uuid.UUID | str | None,
    *,
    title: str = "A decision",
    body: str = "Body text.",
    extra: str = "",
) -> bytes:
    """
    Render a small ADR document.

    :param adr_uuid: UUID written to the frontmatter, or ``None`` to
        omit it (a document that cannot be indexed).
    :param title: Title.
    :param body: Markdown body.
    :param extra: Extra raw frontmatter lines (e.g. ``updates: [...]``).
    :returns: The document bytes.
    """
    uuid_line = "" if adr_uuid is None else f"uuid: {adr_uuid}\n"
    return (
        f"---\n{uuid_line}title: {title}\ndecision-date: 2024-01-01\n"
        f"{extra}---\n{body}\n"
    ).encode()


def erratum(
    adr_uuid: uuid.UUID, target: uuid.UUID, *, title: str, extra: str = ""
) -> bytes:
    """
    Render a small erratum document.

    :param adr_uuid: The erratum's own UUID.
    :param target: Its ``erratum-for`` UUID.
    :param title: Title.
    :param extra: Extra raw frontmatter lines.
    :returns: The document bytes.
    """
    return (
        f"---\nuuid: {adr_uuid}\ntitle: {title}\nerratum-for: {target}\n"
        f"type: editorial\n{extra}---\n## Corrected text\n\nFixed.\n"
    ).encode()
