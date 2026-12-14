"""Integration tests for the per-registration advisory lock."""

import pytest
from sqlalchemy.exc import OperationalError

from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING


def test_lock_blocks_same_registration_only(
    provider: PostgresStoreProvider, impatient: PostgresStoreProvider
) -> None:
    """Ensure the lock excludes other workers for its registration only."""
    with provider.lock_registration("central") as store:
        store.list_registrations(visibility=EVERYTHING)
        with pytest.raises(OperationalError, match="lock timeout"):
            with impatient.lock_registration("central"):
                pass  # pragma: no cover - the lock must not be granted
        with impatient.lock_registration("other") as other:
            assert (
                other.get_registration("other", visibility=EVERYTHING)
                is not None
            )
    with impatient.lock_registration("central") as again:
        assert (
            again.get_registration("central", visibility=EVERYTHING) is not None
        )


def test_lock_is_released_on_rollback(
    provider: PostgresStoreProvider, impatient: PostgresStoreProvider
) -> None:
    """Ensure an error inside the locked unit of work frees the lock."""
    with pytest.raises(RuntimeError):
        with provider.lock_registration("central"):
            raise RuntimeError("boom")
    with impatient.lock_registration("central") as store:
        assert (
            store.get_registration("central", visibility=EVERYTHING) is not None
        )
