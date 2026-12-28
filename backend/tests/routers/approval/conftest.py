"""
Fixtures for the push intake, decision, diff and lifecycle tests.

They add a push token for every source of the router tests.
"""

import pytest
from purveyor.tokens import hash_token
from sqlalchemy import Engine

from tests.routers.approval.support import token_of
from tests.support.catalog import SpaceSpec, add_push_token


@pytest.fixture(autouse=True)
def push_tokens(clean_engine: Engine, spaces: tuple[SpaceSpec, ...]) -> None:
    """
    Store a push token for every source.

    :param clean_engine: The database with the spaces of the test.
    :param spaces: The spaces.
    """
    for space in spaces:
        for source in space.sources:
            assert isinstance(source, str)
            add_push_token(clean_engine, source, hash_token(token_of(source)))
