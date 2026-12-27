"""
Fixtures of the public space tests.

They add the public space P to A and B, and store P's rows (see
:mod:`tests.routers.access.public.support`).
"""

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import SPACE_P, seed_open
from tests.routers.access.support import SPACE_A, SPACE_B
from tests.routers.approval.support import as_user
from tests.support.catalog import SpaceSpec


@pytest.fixture
def spaces() -> tuple[SpaceSpec, ...]:
    """
    Name A and B and the public space P.

    :returns: The spaces.
    """
    return (SPACE_A, SPACE_B, SPACE_P)


@pytest.fixture
def anonymous(
    seeded: TestClient, provider: PostgresStoreProvider
) -> TestClient:
    """
    Store the rows of A, B and P, then drop the session cookie.

    :param seeded: Client with A's and B's rows stored.
    :param provider: Store provider.
    :returns: The client, without a session.
    """
    seed_open(provider)
    seeded.cookies.clear()
    return seeded


@pytest.fixture
def nobody(anonymous: TestClient) -> TestClient:
    """
    Sign in without any permission.

    :param anonymous: Client with every row stored.
    :returns: The client, as ``nobody``.
    """
    as_user(anonymous, sub="nobody", roles=("nobody",))
    return anonymous
