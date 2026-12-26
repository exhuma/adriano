"""
Fixtures for the benchmark-tooling tests.

Reuses the migrated test database fixtures of the storage tests.
"""

from tests.storage.conftest import (  # noqa: F401
    engine,
    migrated_engine,
    provider,
)
