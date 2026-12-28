"""
Fixtures of the HTTP golden tests.

One catalog serves every test: the spaces ``test`` (A), ``second`` (B)
and the public ``open`` (P) of the access tests, seeded with their
canonical rows plus the records that link to P's. The router fixtures
are re-exported here so these tests sit beside, not inside, the router
suites.
"""

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import (
    SPACE_P,
    link_to_p,
    seed_open,
)
from tests.routers.access.support import SPACE_A, SPACE_B, seed_access
from tests.routers.approval.conftest import push_tokens  # noqa: F401
from tests.routers.conftest import (  # noqa: F401
    clean_engine,
    client,
    migrated_engine,
    provider,
)
from tests.support.catalog import SpaceSpec


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name A, B and the public space P.

    :returns: The spaces.
    """
    reviewed = {**SPACE_A.roles, "adr-reviewer": ("review",)}
    return (dataclasses.replace(SPACE_A, roles=reviewed), SPACE_B, SPACE_P)


@pytest.fixture
def world(
    client: TestClient,  # noqa: F811
    provider: PostgresStoreProvider,  # noqa: F811
) -> TestClient:
    """
    Store every row of A, B and P; the client manages them all.

    :param client: Test client.
    :param provider: Store provider.
    :returns: The client.
    """
    seed_access(provider)
    seed_open(provider)
    link_to_p(provider)
    return client
