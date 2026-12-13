"""A stored registration keeps its namespace (storage and service)."""

from pathlib import Path

from app.catalog_config import CatalogConfig, load_catalog_config
from app.domain.issues import Severity
from app.services.registrations import sync_registrations
from app.sources.port import ConfigErrorCode
from app.sources.registry import default_registry
from app.storage.port import PollStatus, RegistrationConfig
from app.storage.postgres.store import PostgresStoreProvider

CATALOG = """
namespaces:
  - {{id: a, title: A}}
  - {{id: b, title: B}}
sources:
  - id: s1
    namespace: {namespace}
    type: filesystem
    root: ./root
    published_ref: local
    intake: [poll, push]
    push_tokens_env: [PUSH]
"""


def load(tmp_path: Path, namespace: str) -> CatalogConfig:
    """
    Load a catalog with one source in *namespace*.

    :param tmp_path: Temporary directory.
    :param namespace: Namespace of the source.
    :returns: The configuration.
    """
    path = tmp_path / "catalog.yaml"
    path.write_text(CATALOG.format(namespace=namespace), encoding="utf-8")
    return load_catalog_config(
        path, env={"PUSH": "token"}, registry=default_registry()
    )


def test_storage_never_updates_the_namespace_of_a_stored_registration(
    provider: PostgresStoreProvider,
) -> None:
    """Ensure an upsert with another namespace leaves the stored one."""
    with provider.unit_of_work() as store:
        store.sync_registrations(
            [RegistrationConfig(id="x", namespace="a", type="t", config={})]
        )
        store.sync_registrations(
            [RegistrationConfig(id="x", namespace="b", type="u", config={})]
        )
        stored = store.get_registration("x")

    assert stored is not None
    assert stored.namespace == "a"
    assert stored.type == "u"


def test_unchanged_namespace_leaves_the_configuration_as_loaded(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure a first sync and a repeat sync return the same config."""
    config = load(tmp_path, "a")

    first = sync_registrations(provider, config)
    second = sync_registrations(provider, config)

    assert first is config and second is config
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1")
    assert stored is not None
    assert stored.namespace == "a" and stored.enabled


def test_moved_registration_is_disabled_with_the_stored_namespace(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure the effective config and the database agree on a move."""
    sync_registrations(provider, load(tmp_path, "a"))

    effective = sync_registrations(provider, load(tmp_path, "b"))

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
        stored = store.get_registration("s1")
    assert stored is not None
    assert stored.namespace == "a"
    assert stored.enabled is False
    assert stored.config_error == message
    assert stored.last_status is PollStatus.DISABLED


def test_moving_back_reenables_the_registration(
    provider: PostgresStoreProvider, tmp_path: Path
) -> None:
    """Ensure restoring the stored namespace clears the error."""
    sync_registrations(provider, load(tmp_path, "a"))
    sync_registrations(provider, load(tmp_path, "b"))

    effective = sync_registrations(provider, load(tmp_path, "a"))

    assert effective is not None
    assert not any("changed" in p.message for p in effective.problems)
    assert effective.sources[0].enabled
    with provider.unit_of_work() as store:
        stored = store.get_registration("s1")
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
