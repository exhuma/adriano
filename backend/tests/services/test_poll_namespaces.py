"""
Polling works within one namespace.

Registration ``one`` is in namespace ``test``, ``two`` in ``second``.
The same UUID in both is two ADRs: each namespace has its own holder,
and a duplicate is only a duplicate within one namespace. A poll of one
namespace never clears, releases or deletes anything of another, and a
namespace removed from the configuration keeps its rows.
"""

import uuid
from pathlib import Path

from app.domain.identity import AdrId
from app.storage.postgres.store import PostgresStoreProvider
from tests.fakes import FakeSource
from tests.services.test_polling import adr, make_config, service
from tests.storage.conftest import EVERYTHING

X = uuid.UUID("5e1f0000-0000-4000-8000-000000000002")
A = "doc/decisions/2024-01-01-a.md"
B = "doc/decisions/2024-01-02-b.md"
NO_UUID = "---\ntitle: No identity\n---\nBody.\n"
#: Registration ``one`` is in ``test``, ``two`` in ``second``.
NAMESPACES = {"one": "test", "two": "second"}


async def test_same_uuid_in_two_namespaces_is_held_twice(
    tmp_path: Path, provider: PostgresStoreProvider
) -> None:
    """Ensure each namespace publishes its copy and nothing is queued."""
    one, two = FakeSource(), FakeSource()
    one.put("platform", A, adr("Here", X), "t1")
    two.put("platform", A, adr("There", X), "t1")
    config = make_config(
        tmp_path, {"one": one, "two": two}, ["one", "two"], NAMESPACES
    )

    (here_outcome,) = await service(provider, config, "test").poll_all()
    (there_outcome,) = await service(provider, config, "second").poll_all()

    with provider.unit_of_work() as store:
        here = store.get_published(AdrId("test", X), visibility=EVERYTHING)
        there = store.get_published(AdrId("second", X), visibility=EVERYTHING)
        queued = store.list_not_indexed(visibility=EVERYTHING)
    assert (here_outcome.counts.created, there_outcome.counts.created) == (1, 1)
    assert here is not None and here.title == "Here"
    assert there is not None and there.title == "There"
    assert queued == []


async def test_duplicate_is_queued_only_within_its_namespace(
    tmp_path: Path, provider: PostgresStoreProvider
) -> None:
    """Ensure a copy in the same namespace loses; the other keeps its own."""
    one, two = FakeSource(), FakeSource()
    one.put("platform", A, adr("Here", X), "t1")
    two.put("platform", A, adr("There", X), "t1")
    two.put("platform", B, adr("Copy", X), "t1")
    config = make_config(
        tmp_path, {"one": one, "two": two}, ["one", "two"], NAMESPACES
    )

    await service(provider, config, "test").poll_all()
    await service(provider, config, "second").poll_all()

    with provider.unit_of_work() as store:
        here = store.get_published(AdrId("test", X), visibility=EVERYTHING)
        there = store.get_published(AdrId("second", X), visibility=EVERYTHING)
        [entry] = store.list_not_indexed(visibility=EVERYTHING)
    assert here is not None and (here.source_id, here.path) == ("one", A)
    assert there is not None and (there.source_id, there.path) == ("two", A)
    assert (entry.namespace, entry.key.source_id, entry.key.path) == (
        "second",
        "two",
        B,
    )
    assert entry.holder_uuid == X


async def test_poll_of_one_namespace_never_clears_another(
    tmp_path: Path, provider: PostgresStoreProvider
) -> None:
    """Ensure a poll keeps another namespace's records and entries."""
    one, two = FakeSource(), FakeSource()
    one.put("platform", A, adr("Here", X), "t1")
    two.put("platform", A, adr("There", X), "t1")
    two.put("platform", B, NO_UUID, "t1")
    config = make_config(
        tmp_path, {"one": one, "two": two}, ["one", "two"], NAMESPACES
    )
    await service(provider, config, "second").poll_all()

    await service(provider, config, "test").poll_all()

    with provider.unit_of_work() as store:
        there = store.get_published(AdrId("second", X), visibility=EVERYTHING)
        queued = store.list_not_indexed(visibility=EVERYTHING)
    assert there is not None and (there.source_id, there.path) == ("two", A)
    assert [(e.namespace, e.key.path) for e in queued] == [("second", B)]


async def test_poll_of_one_namespace_never_releases_another_holder(
    tmp_path: Path, provider: PostgresStoreProvider
) -> None:
    """Ensure a claim in another namespace leaves the holder in place."""
    one, two = FakeSource(), FakeSource()
    one.put("platform", A, adr("Here", X), "t1")
    config = make_config(
        tmp_path, {"one": one, "two": two}, ["one", "two"], NAMESPACES
    )
    await service(provider, config, "test").poll_all()
    two.put("platform", B, adr("There", X), "t1")

    (outcome,) = await service(provider, config, "second").poll_all()

    with provider.unit_of_work() as store:
        here = store.get_published(AdrId("test", X), visibility=EVERYTHING)
        there = store.get_published(AdrId("second", X), visibility=EVERYTHING)
    assert (outcome.counts.created, outcome.counts.moved) == (1, 0)
    assert here is not None and (here.source_id, here.path) == ("one", A)
    assert there is not None and (there.source_id, there.path) == ("two", B)


async def test_removed_namespace_survives_sync_and_poll(
    tmp_path: Path, provider: PostgresStoreProvider
) -> None:
    """Ensure a namespace dropped from the config keeps every row."""
    one, two = FakeSource(), FakeSource()
    two.put("platform", A, adr("There", X), "t1")
    both = make_config(
        tmp_path, {"one": one, "two": two}, ["one", "two"], NAMESPACES
    )
    await service(provider, both, "second").poll_all()
    only_test = make_config(tmp_path, {"one": one}, ["one"])

    await service(provider, only_test, "test").poll_all()

    with provider.unit_of_work() as store:
        registration = store.get_registration("two", visibility=EVERYTHING)
        there = store.get_published(AdrId("second", X), visibility=EVERYTHING)
    assert registration is not None
    assert (registration.enabled, registration.config_error) == (True, None)
    assert there is not None and (there.source_id, there.path) == ("two", A)
