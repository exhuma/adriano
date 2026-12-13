"""
Fixtures of the per-namespace access tests.

Overrides the router tests' ``catalog_file`` with namespaces A and B
and their grants (see :mod:`tests.routers.access.support`).
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.support import (
    A_ENTRY,
    ACCESS,
    B_ENTRY,
    GRANTS,
    A,
    B,
    break_sources,
    not_indexed_entry,
    seed_records,
)
from tests.routers.approval.support import as_user, catalog_yaml


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    """
    Write the catalog with namespaces A and B and their grants.

    :param tmp_path: Pytest temporary directory.
    :returns: The file path.
    """
    root = tmp_path / "root"
    root.mkdir()
    path = tmp_path / "catalog.yaml"
    text = catalog_yaml(
        root, second="global", access=ACCESS, namespace_access=GRANTS
    )
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def seeded(client: TestClient, provider: PostgresStoreProvider) -> TestClient:
    """
    Store the rows of A and B, then sign in as the reader of A.

    :param client: Test client (its lifespan synced the registrations).
    :param provider: Store provider.
    :returns: The client, as ``reader-a``.
    """
    seed_records(provider)
    with provider.unit_of_work() as store:
        store.put_not_indexed(not_indexed_entry(B_ENTRY, B))
        store.put_not_indexed(not_indexed_entry(A_ENTRY, A))
    break_sources(provider)
    as_user(client, sub="reader", roles=("reader-a",))
    return client
