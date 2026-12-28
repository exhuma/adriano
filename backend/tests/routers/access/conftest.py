"""
Fixtures of the per-space access tests.

They replace the spaces of the router tests by A and B (see
:mod:`tests.routers.access.support`).
"""

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.support import SPACE_A, SPACE_B, seed_access
from tests.routers.approval.support import as_user
from tests.support.catalog import SpaceSpec


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name the spaces A and B.

    :returns: The spaces.
    """
    return (SPACE_A, SPACE_B)


@pytest.fixture
def seeded(client: TestClient, provider: PostgresStoreProvider) -> TestClient:
    """
    Store the rows of A and B, then sign in as the reader of A.

    :param client: Test client.
    :param provider: Store provider.
    :returns: The client, as ``reader-a``.
    """
    seed_access(provider)
    as_user(client, sub="reader", roles=("reader-a",))
    return client
