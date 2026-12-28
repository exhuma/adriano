"""Tests for the visibility the diff service is given."""

import uuid

import pytest

from app.auth.access import CallerAccess, SpaceAccess
from app.domain.identity import AdrId
from app.domain.space_settings import SpaceSettings, SpaceVisibility
from app.errors import NotFoundError
from app.services.diff import diff_record
from app.services.record_lookup import RecordAddress
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import put_record

X = uuid.UUID("6a1f0000-0000-4000-8000-0000000000d1")
ADDRESS = RecordAddress(AdrId("test", X))
#: A caller who sees the public space ``test`` at the published
#: level only.
PUBLIC_READER = CallerAccess(
    (
        SpaceAccess(
            slug="test",
            name="Test",
            description="",
            settings=SpaceSettings(visibility=SpaceVisibility.PUBLIC),
            accepts_shared_runners=True,
            permissions=frozenset(),
        ),
    )
)


def test_published_level_caller_cannot_compare(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure SQL hides a public space's record from a diff."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=X))
        readable = diff_record(
            store, ADDRESS, visibility=PUBLIC_READER.visibility
        )
        with pytest.raises(NotFoundError) as caught:
            diff_record(
                store, ADDRESS, visibility=PUBLIC_READER.read_visibility
            )
    assert readable.adr_uuid == X
    assert caught.value.code == "record_not_found"
