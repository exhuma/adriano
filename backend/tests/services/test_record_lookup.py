"""Tests for addressing a record by namespace, ADR UUID and ref."""

import dataclasses
import uuid

import pytest

from app.domain.identity import AdrId
from app.domain.visibility import Visibility
from app.errors import NotFoundError
from app.services.record_lookup import (
    RecordAddress,
    find_record,
    require_record,
)
from app.storage.port import RecordState
from app.storage.postgres.store import PostgresStoreProvider
from tests.storage.conftest import EVERYTHING, put_record

X = uuid.UUID("6a1f0000-0000-4000-8000-000000000001")
XID = AdrId("test", X)
#: Sees ``elsewhere`` too, so only the address can rule a record out.
BOTH = Visibility.internal(["test", "elsewhere"])


def test_published_row_is_the_default(provider: PostgresStoreProvider) -> None:
    """Ensure no ref picks the published row, a ref its candidate."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=X))
        store.upsert_candidate(put_record(store, adr_uuid=X, ref="feature"))
        default = find_record(store, RecordAddress(XID), visibility=EVERYTHING)
        candidate = find_record(
            store, RecordAddress(XID, "feature"), visibility=EVERYTHING
        )
        by_published_ref = find_record(
            store, RecordAddress(XID, "main"), visibility=EVERYTHING
        )
        missing = find_record(
            store, RecordAddress(XID, "nope"), visibility=EVERYTHING
        )
    assert default is not None and default.kind is RecordState.PUBLISHED
    assert candidate is not None and candidate.kind is RecordState.CANDIDATE
    assert by_published_ref is not None
    assert by_published_ref.kind is RecordState.PUBLISHED
    assert missing is None


def test_unpublished_adr_shows_its_newest_candidate(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure an ADR with candidates only is found by its UUID."""
    with provider.unit_of_work() as store:
        older = put_record(store, adr_uuid=X, ref="a", title="Older")
        store.upsert_candidate(older)
    with provider.unit_of_work() as store:
        newer = dataclasses.replace(
            put_record(store, adr_uuid=X, ref="b", body="Newer."),
            title="Newer",
        )
        store.upsert_candidate(newer)
        found = find_record(store, RecordAddress(XID), visibility=EVERYTHING)
        nothing = find_record(
            store,
            RecordAddress(AdrId("test", uuid.uuid4())),
            visibility=EVERYTHING,
        )
    assert found is not None and found.title == "Newer"
    assert nothing is None


def test_other_namespace_does_not_find_the_record(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure the same UUID under another namespace finds nothing."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=X))
        store.upsert_candidate(put_record(store, adr_uuid=X, ref="feature"))
        default = find_record(
            store, RecordAddress(AdrId("elsewhere", X)), visibility=BOTH
        )
        candidate = find_record(
            store,
            RecordAddress(AdrId("elsewhere", X), "feature"),
            visibility=BOTH,
        )
    assert (default, candidate) == (None, None)


def test_hidden_namespace_finds_nothing(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a caller who cannot see the namespace finds no row of it."""
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=X))
        store.upsert_candidate(put_record(store, adr_uuid=X, ref="feature"))
        hidden = Visibility.internal(["second"])
        found = [
            find_record(store, RecordAddress(XID, ref), visibility=hidden)
            for ref in (None, "main", "feature")
        ]
        empty = find_record(store, RecordAddress(XID), visibility=Visibility())
    assert (found, empty) == ([None, None, None], None)


def test_published_visibility_finds_no_candidate(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure published-only visibility finds the published row only."""
    only_published = Visibility(published=frozenset({"test"}))
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=X))
        store.upsert_candidate(put_record(store, adr_uuid=X, ref="feature"))
        unpublished = put_record(store, path="doc/decisions/b.md", ref="draft")
        store.upsert_candidate(unpublished)
        default = find_record(
            store, RecordAddress(XID), visibility=only_published
        )
        candidate = find_record(
            store, RecordAddress(XID, "feature"), visibility=only_published
        )
        draft = find_record(
            store, RecordAddress(unpublished.id), visibility=only_published
        )
    assert default is not None and default.kind is RecordState.PUBLISHED
    assert (candidate, draft) == (None, None)


@pytest.mark.parametrize(
    ("ref", "message"),
    [
        (None, f"record test:{X} not found"),
        ("nope", f"record test:{X} at ref 'nope' not found"),
    ],
    ids=["published", "candidate"],
)
def test_require_record_answers_a_hidden_row_like_an_unknown_one(
    provider: PostgresStoreProvider, ref: str | None, message: str
) -> None:
    """Ensure the one 404 names the address, never why it was not found."""
    hidden = Visibility.internal(["elsewhere"])
    with provider.unit_of_work() as store:
        store.upsert_published(put_record(store, adr_uuid=X))
        found = require_record(store, RecordAddress(XID), visibility=EVERYTHING)
        with pytest.raises(NotFoundError) as raised:
            require_record(store, RecordAddress(XID, ref), visibility=hidden)

    assert found.id == XID
    assert (raised.value.message, raised.value.code) == (
        message,
        "record_not_found",
    )
