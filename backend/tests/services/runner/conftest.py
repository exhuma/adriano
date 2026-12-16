"""
Fixtures of the ingest runner tests.

``config`` loads :data:`~tests.services.runner.support.CATALOG` with
fake sources, ``clock`` is a fake monotonic clock and ``build`` builds
runners of namespace ``test`` and closes them after the test.
"""

import functools
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import fields
from pathlib import Path
from typing import Any

import pytest

from app.catalog_config import CatalogConfig
from app.runner_composition import BestEffortWrites, job_context
from app.services.ingest_runner import (
    IngestRunner,
    RunnerOptions,
    RunnerParts,
)
from app.sources.registry import default_registry
from app.storage.postgres.runner_lease import RunnerLease
from app.storage.postgres.store import PostgresStoreProvider
from tests.config_helpers import load
from tests.fakes import FakeSource, FakeSourceType
from tests.services.runner.support import CATALOG, Build
from tests.services.test_polling import A, adr
from tests.storage.conftest import database_url_for_tests
from tests.support.jobs import FakeClock


@pytest.fixture
def config(tmp_path: Path) -> CatalogConfig:
    """
    Load the runner's catalog with one pollable fake registration.

    :param tmp_path: Temporary directory.
    :returns: The configuration.
    """
    world = FakeSource()
    world.put("platform", A, adr("A"), "t1")
    registry = default_registry()
    registry.register(
        "fake", FakeSourceType({"w": world, "empty": FakeSource()})
    )
    return load(tmp_path, CATALOG, {}, registry)


@pytest.fixture
def clock() -> FakeClock:
    """
    Provide a fake monotonic clock.

    :returns: The clock.
    """
    return FakeClock()


_PARTS = {f.name for f in fields(RunnerParts)}


@pytest.fixture
def build(
    provider: PostgresStoreProvider,
    config: CatalogConfig,
    clock: FakeClock,
    tmp_path: Path,
) -> Iterator[Build]:
    """
    Build runners of namespace ``test``; close them after the test.

    Keyword arguments replace fields of :class:`RunnerParts` or
    :class:`RunnerOptions`. Each runner gets a lease of its own unless
    one is given. The watchdog's exit is recorded, never carried out:
    a fake clock moved far makes the loop look hung.

    :param provider: Store provider.
    :param config: The runner's catalog.
    :param clock: Fake clock.
    :param tmp_path: Temporary directory (liveness file).
    :returns: The factory.
    """
    with ExitStack() as stack:
        built: list[IngestRunner] = []
        exits: list[int] = []

        def make(**changes: Any) -> IngestRunner:
            lease = changes.pop("lease", None) or stack.enter_context(
                RunnerLease(database_url_for_tests(), "test")
            )
            parts: dict[str, Any] = {
                "provider": provider,
                "lease": lease,
                "schema_ready": lambda: True,
                "context": functools.partial(job_context, provider, config),
                "best_effort": BestEffortWrites(provider),
                "clock": clock,
                "terminate": exits.append,
            }
            options: dict[str, Any] = {
                "namespace": "test",
                "instance_id": "runner-test",
                "version": "1.0",
                "poll_interval_minutes": 15,
                "schema_retry_seconds": 0,
                "standby_retry_seconds": 0,
                "liveness_path": tmp_path / "alive",
            }
            for name, value in changes.items():
                (parts if name in _PARTS else options)[name] = value
            runner = IngestRunner(
                RunnerParts(**parts), RunnerOptions(**options)
            )
            built.append(runner)
            return runner

        yield make
        for runner in built:
            runner.close()
