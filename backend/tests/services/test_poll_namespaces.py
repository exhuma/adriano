"""
Polling applies the holder rule per namespace.

Registration ``one`` is in namespace ``test``, ``two`` in ``second``.
The same UUID in both is two ADRs: each namespace has its own holder,
and a duplicate is only a duplicate within one namespace.
"""

import uuid
from pathlib import Path

from app.catalog_config import CatalogConfig, load_catalog_config
from app.domain.identity import AdrId
from app.services.polling import PollingService
from app.sources.registry import default_registry
from app.storage.postgres.store import PostgresStoreProvider
from tests.fakes import FakeSource, FakeSourceType
from tests.services.test_polling import adr, service

X = uuid.UUID("5e1f0000-0000-4000-8000-000000000002")
A = "doc/decisions/2024-01-01-a.md"
B = "doc/decisions/2024-01-02-b.md"


def build(
    tmp_path: Path,
    provider: PostgresStoreProvider,
    worlds: dict[str, FakeSource],
) -> PollingService:
    """
    Configure ``one`` in namespace ``test`` and ``two`` in ``second``.

    :param tmp_path: Temporary directory.
    :param provider: Store provider.
    :param worlds: Fake sources of ``one`` and ``two``.
    :returns: The polling service.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(
        "namespaces: [{id: test, title: Test}, {id: second, title: Two}]\n"
        "sources:\n"
        "  - {id: one, namespace: test, type: fake, world: one, "
        "published_ref: main}\n"
        "  - {id: two, namespace: second, type: fake, world: two, "
        "published_ref: main}\n",
        encoding="utf-8",
    )
    registry = default_registry()
    registry.register("fake", FakeSourceType(worlds))
    config: CatalogConfig = load_catalog_config(path, env={}, registry=registry)
    return service(provider, config)


async def test_same_uuid_in_two_namespaces_is_held_twice(
    tmp_path: Path, provider: PostgresStoreProvider
) -> None:
    """Ensure each namespace publishes its copy and nothing is queued."""
    one, two = FakeSource(), FakeSource()
    one.put("platform", A, adr("Here", X), "t1")
    two.put("platform", A, adr("There", X), "t1")
    polling = build(tmp_path, provider, {"one": one, "two": two})

    outcomes = await polling.poll_all()

    with provider.unit_of_work() as store:
        here = store.get_published(AdrId("test", X))
        there = store.get_published(AdrId("second", X))
        queued = store.list_not_indexed()
    assert [o.counts.created for o in outcomes] == [1, 1]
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
    polling = build(tmp_path, provider, {"one": one, "two": two})

    await polling.poll_all()

    with provider.unit_of_work() as store:
        here = store.get_published(AdrId("test", X))
        there = store.get_published(AdrId("second", X))
        [entry] = store.list_not_indexed()
    assert here is not None and (here.source_id, here.path) == ("one", A)
    assert there is not None and (there.source_id, there.path) == ("two", A)
    assert (entry.namespace, entry.key.source_id, entry.key.path) == (
        "second",
        "two",
        B,
    )
    assert entry.holder_uuid == X
