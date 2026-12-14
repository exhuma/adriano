"""A stored registration keeps its namespace (storage and service)."""

from pathlib import Path

import pytest

from app.catalog_config import CatalogConfig, load_catalog_config
from app.domain.issues import Severity
from app.domain.visibility import Visibility
from app.services.registrations import sync_namespace, sync_registrations
from app.sources.port import ConfigErrorCode
from app.sources.registry import default_registry
from app.storage.port import PollStatus, RegistrationConfig
from app.storage.postgres.store import PostgresStoreProvider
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
        "namespace changed from a to b; give the registration a new id "
        "to move it"
    )
    assert source.config_error == message
    assert effective.problems[-1].severity is Severity.ERROR
    assert message in effective.problems[-1].message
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

    effective = sync_namespace(provider, catalog(tmp_path, "b"), "b")

    assert effective is not None
    (source,) = effective.sources
    assert (source.namespace, source.enabled) == ("a", False)
    assert source.config_error_code is ConfigErrorCode.NAMESPACE_CHANGED
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1", visibility=BOTH)
    assert stored is not None
    assert (stored.namespace, stored.enabled) == ("a", True)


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
