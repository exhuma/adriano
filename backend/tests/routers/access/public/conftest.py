"""
Fixtures of the public namespace tests.

Overrides the access tests' ``catalog_file`` with the public namespace
P next to A and B, and stores P's rows (see
:mod:`tests.routers.access.public.support`).
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.storage.postgres.store import PostgresStoreProvider
from tests.routers.access.public.support import public_catalog, seed_open
from tests.routers.approval.support import as_user


@pytest.fixture
def catalog_file(tmp_path: Path) -> Path:
    """
    Write the catalog of A and B plus the public namespace P.

    :param tmp_path: Pytest temporary directory.
    :returns: The file path.
    """
    root = tmp_path / "root"
    root.mkdir()
    path = tmp_path / "catalog.yaml"
    path.write_text(public_catalog(root), encoding="utf-8")
    return path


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
    Sign in without any grant.

    :param anonymous: Client with every row stored.
    :returns: The client, as ``nobody``.
    """
    as_user(anonymous, sub="nobody", roles=("nobody",))
    return anonymous
