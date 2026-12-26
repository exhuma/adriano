"""
Fixtures of the HTTP golden tests.

One catalog serves every test: namespaces ``test`` (A), ``second`` (B)
and the public ``open`` (P) of the access tests, seeded with their
canonical rows plus the records that link to P's. The router fixtures
are re-exported here so these tests sit beside, not inside, the router
suites.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    link_to_p,
    public_catalog,
    seed_open,
)
from tests.routers.access.support import seed_access
from tests.routers.approval.conftest import (  # noqa: F401
    make_client,
    push_tokens,
    root,
)
from tests.routers.conftest import (  # noqa: F401
    clean_engine,
    client,
    migrated_engine,
    provider,
    router_settings,
)


@pytest.fixture
def catalog_file(tmp_path: Path, root: Path) -> Path:  # noqa: F811
    """
    Write the catalog of A, B and the public namespace P.

    :param tmp_path: Pytest temporary directory.
    :param root: Filesystem root.
    :returns: The file path.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(public_catalog(root), encoding="utf-8")
    return path


@pytest.fixture
def world(
    client: TestClient,  # noqa: F811
    provider: PostgresStoreProvider,  # noqa: F811
) -> TestClient:
    """
    Store every row of A, B and P; the client is an ``admin``.

    :param client: Test client (lifespan synced the registrations).
    :param provider: Store provider.
    :returns: The admin client.
    """
    seed_access(provider)
    seed_open(provider)
    link_to_p(provider)
    return client
