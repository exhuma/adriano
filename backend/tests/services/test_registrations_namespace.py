"""A stored registration keeps its namespace (storage and service)."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig, load_catalog_config
from app.domain.issues import Severity
from app.domain.visibility import Visibility
from app.services.registrations import (
    IngestScope,
    sync_namespace,
    sync_registrations,
)
from app.sources.port import ConfigErrorCode
from app.sources.registry import default_registry
from app.storage.port import PollStatus, RegistrationConfig
from app.storage.postgres.store import (
    PostgresCatalogStore,
    PostgresStoreProvider,
)
from tests.config_helpers import SOURCE, load

CATALOG = """
namespaces:
  - {id: a, title: A}
  - {id: b, title: B}
sources:"""
#: Sees both namespaces of this module.
BOTH = Visibility.internal(["a", "b"])
INTAKE = """    intake: [poll, push]
    push_tokens_env: [PUSH]
"""


def catalog(tmp_path: Path, namespace: str) -> CatalogConfig:
    """
    Load the catalog with its one source in *namespace*.

    :param tmp_path: Temporary directory.
    :param namespace: Namespace of the source.
    :returns: The configuration.
    """
    text = CATALOG + SOURCE.format(namespace=namespace) + INTAKE
    return load(tmp_path, text, {"PUSH": "token"})


def race_before_upsert(
    monkeypatch: pytest.MonkeyPatch,
    namespace: str,
    competing: Callable[[], None],
) -> None:
    """
    Run a competing sync once, right before the upsert of a namespace.

    The sync under test has read the stored namespaces by then, so the
    competing sync's rows land between its read and its upsert.

    :param monkeypatch: Monkeypatch fixture.
    :param namespace: The namespace whose upsert the race precedes.
    :param competing: The competing sync (its own unit of work).
    """
    original = PostgresCatalogStore.sync_registrations
    pending = [competing]

    def racing(
        store: PostgresCatalogStore,
        synced: str,
        registrations: Sequence[RegistrationConfig],
    ) -> None:
        if pending and synced == namespace:
            pending.pop()()
        original(store, synced, registrations)

    monkeypatch.setattr(PostgresCatalogStore, "sync_registrations", racing)


def test_storage_never_takes_over_a_registration_of_another_namespace(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure a sync of another namespace leaves a stored registration."""
    with provider.unit_of_work() as store:
        store.sync_registrations(
            "a",
            [RegistrationConfig(id="x", namespace="a", type="t", config={})],
        )
        store.sync_registrations(
            "b",
            [RegistrationConfig(id="x", namespace="b", type="u", config={})],
        )
        stored = store.get_registration("x", visibility=BOTH)

    assert stored is not None
    assert (stored.namespace, stored.type, stored.enabled) == ("a", "t", True)


def test_unchanged_namespace_leaves_the_configuration_as_loaded(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a first sync and a repeat sync return the same config."""
    config = catalog(tmp_path, "a")

    first = sync_registrations(provider, config)
    second = sync_registrations(provider, config)

    assert first is config and second is config
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert stored.namespace == "a" and stored.enabled


def test_moved_registration_is_disabled_with_the_stored_namespace(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure the effective config and the database agree on a move."""
    sync_registrations(provider, catalog(tmp_path, "a"))

    effective = sync_registrations(provider, catalog(tmp_path, "b"))

    assert effective is not None
    (source,) = effective.sources
    assert source.namespace == "a"
    assert not source.enabled and not source.pollable
    assert source.binding is None
    assert source.push_tokens == ()
    assert source.config_error_code is ConfigErrorCode.NAMESPACE_CHANGED
    message = (
        "its namespace changed in catalog.yaml; give the registration a "
        "new id to move it"
    )
    assert source.config_error == message
    problem = effective.problems[-1]
    assert problem.severity is Severity.ERROR
    assert problem.message == (
        "disabled: namespace changed from a to b; give the registration a "
        "new id to move it"
    )
    assert (problem.namespace, problem.source_id) == ("a", "s1")
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert stored.namespace == "a"
    assert stored.enabled is False
    assert stored.config_error == message
    assert stored.last_status is PollStatus.DISABLED


def test_moved_registration_is_not_taken_over_by_the_new_namespace(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure the new namespace's own sync leaves a moved registration."""
    sync_registrations(provider, catalog(tmp_path, "a"))

    scope = sync_namespace(provider, catalog(tmp_path, "b"), "b")

    assert (scope.namespace, scope.sources) == ("b", ())
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert (stored.namespace, stored.enabled) == ("a", True)


@pytest.mark.parametrize("synced", ["a", "b"])
def test_namespace_sync_reports_a_moved_registration(
    provider: PostgresStoreProvider, tmp_path: Path, synced: str
) -> None:
    """Ensure both the old and the new namespace's sync report the move."""
    sync_registrations(provider, catalog(tmp_path, "a"))

    scope = sync_namespace(provider, catalog(tmp_path, "b"), synced)

    (problem,) = scope.problems
    assert problem.severity is Severity.ERROR
    assert (problem.namespace, problem.source_id) == ("a", "s1")
    assert problem.message.startswith("disabled: namespace changed from a ")


def test_namespace_sync_leaves_out_other_namespaces_moves(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a namespace the move does not concern reports nothing."""
    sync_registrations(provider, catalog(tmp_path, "a"))
    three = load(
        tmp_path,
        "namespaces: [{id: a, title: A}, {id: b, title: B}, "
        "{id: c, title: C}]\nsources:" + SOURCE.format(namespace="b"),
    )

    scope = sync_namespace(provider, three, "c")

    assert scope.problems == ()


def test_move_out_of_a_removed_namespace_leaves_its_row(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a move out of a dropped namespace is caught, its row kept."""
    sync_registrations(provider, catalog(tmp_path, "b"))
    only_a = "namespaces: [{id: a, title: A}]\nsources:"

    effective = sync_registrations(
        provider, load(tmp_path, only_a + SOURCE.format(namespace="a"))
    )

    assert effective is not None
    (source,) = effective.sources
    assert (source.namespace, source.enabled) == ("b", False)
    assert source.config_error_code is ConfigErrorCode.NAMESPACE_CHANGED
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert (stored.namespace, stored.enabled) == ("b", True)
    assert stored.config_error is None


def test_sync_namespace_refuses_a_namespace_that_is_not_configured(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a removed namespace cannot be synced (its rows stay)."""
    config = catalog(tmp_path, "a")

    with pytest.raises(ValueError, match="'gone' is not configured"):
        sync_namespace(provider, config, "gone")


def test_sync_namespace_refuses_a_file_that_did_not_load(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a configuration that did not load configures no namespace."""
    config = load_catalog_config(
        tmp_path / "missing.yaml", env={}, registry=default_registry()
    )

    with pytest.raises(ValueError, match="'a' is not configured"):
        sync_namespace(provider, config, "a")


def test_sync_namespace_returns_the_scope_as_stored(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure the scope holds the namespace's registrations, enabled."""
    scope = sync_namespace(provider, catalog(tmp_path, "a"), "a")

    assert scope.namespace == "a"
    assert [(s.id, s.enabled) for s in scope.sources] == [("s1", True)]
    assert scope.problems == ()


def test_sync_freezes_an_id_another_namespace_stored_meanwhile(
    provider: PostgresStoreProvider,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure an id taken between the read and the upsert leaves the scope."""
    in_a = catalog(tmp_path, "a")
    in_b = catalog(tmp_path, "b")
    race_before_upsert(
        monkeypatch, "b", lambda: sync_namespace(provider, in_a, "a")
    )

    scope = sync_namespace(provider, in_b, "b")

    assert (scope.namespace, scope.sources) == ("b", ())
    assert [p.source_id for p in scope.problems] == ["s1"]
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert (stored.namespace, stored.enabled) == ("a", True)


def test_sync_registrations_reports_an_id_taken_meanwhile(
    provider: PostgresStoreProvider,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure the effective config freezes the taken id in its namespace."""
    in_a = catalog(tmp_path, "a")
    only_b = load(
        tmp_path,
        "namespaces: [{id: a, title: A}, {id: b, title: B}]\nsources:"
        + SOURCE.format(namespace="b"),
    )
    race_before_upsert(
        monkeypatch, "b", lambda: sync_namespace(provider, in_a, "a")
    )

    effective = sync_registrations(provider, only_b)

    assert effective is not None
    (source,) = effective.sources
    assert (source.namespace, source.enabled) == ("a", False)
    assert source.config_error_code is ConfigErrorCode.NAMESPACE_CHANGED


def test_scope_refuses_a_registration_of_another_namespace(
    tmp_path: Path,
) -> None:
    """Ensure a scope never holds a registration of another namespace."""
    (source,) = catalog(tmp_path, "a").sources

    with pytest.raises(ValueError, match=r"\['s1'\] are not in namespace 'b'"):
        IngestScope("b", (source,))
    with pytest.raises(ValueError, match="not in namespace 'a'"):
        IngestScope("a", (source, replace(source, id="s2", namespace="b")))


def test_scope_of_refuses_a_namespace_that_is_not_configured(
    tmp_path: Path,
) -> None:
    """Ensure no empty scope is built for a removed namespace."""
    config = catalog(tmp_path, "a")

    with pytest.raises(ValueError, match="'gone' is not configured"):
        IngestScope.of(config, "gone")


def test_moving_back_reenables_the_registration(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure restoring the stored namespace clears the error."""
    sync_registrations(provider, catalog(tmp_path, "a"))
    sync_registrations(provider, catalog(tmp_path, "b"))

    effective = sync_registrations(provider, catalog(tmp_path, "a"))

    assert effective is not None
    assert not any("changed" in p.message for p in effective.problems)
    assert effective.sources[0].enabled
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert stored.enabled and stored.config_error is None


def test_sync_is_skipped_for_an_unreadable_file(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a missing file returns ``None`` and syncs nothing."""
    config = load_catalog_config(
        tmp_path / "missing.yaml", env={}, registry=default_registry()
    )

    assert sync_registrations(provider, config) is None
