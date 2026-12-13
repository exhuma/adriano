"""
Sync configured source registrations into storage.

Run at application startup and by the CLI before polling. Configured
registrations are inserted or updated (invalid ones disabled with their
``config_error``); stored registrations no longer configured are
disabled, never deleted (see
:meth:`app.storage.port.CatalogStore.sync_registrations`).

A registration keeps the namespace it was stored with. When the
configuration gives a stored registration another namespace, the sync
keeps the stored one and disables the registration (code
:attr:`~app.sources.port.ConfigErrorCode.NAMESPACE_CHANGED`): moving a
project means a new registration id. :func:`sync_registrations` returns
the *effective* configuration, in which such a registration is replaced
by a disabled one (stored namespace, no binding, no push tokens) and
the problem is reported, so the runtime agrees with the database.

The sync only runs when the configuration file was read and parsed: a
missing or unparseable file is a deployment problem that must not
disable every registration as a side effect.

Public API: :func:`sync_registrations`, :func:`effective_config`.
"""

from collections.abc import Iterable
from dataclasses import replace

from app.catalog_config import CatalogConfig, ConfigFileStatus, ConfigProblem
from app.domain.issues import Severity
from app.domain.visibility import Visibility
from app.source_config import SourceRegistration
from app.sources.port import ConfigErrorCode
from app.storage.port import CatalogStoreProvider, Registration


def _freeze_namespace(
    source: SourceRegistration, stored_namespace: str
) -> SourceRegistration:
    """
    Replace a registration moved to another namespace by a disabled one.

    :param source: The configured registration.
    :param stored_namespace: The namespace it is stored with.
    :returns: A disabled registration in the stored namespace.
    """
    return replace(
        source,
        namespace=stored_namespace,
        enabled=False,
        config_error=(
            f"namespace changed from {stored_namespace} to "
            f"{source.namespace}; give the registration a new id to move it"
        ),
        config_error_code=ConfigErrorCode.NAMESPACE_CHANGED,
        push_tokens=(),
        binding=None,
    )


def effective_config(
    config: CatalogConfig, stored: Iterable[Registration]
) -> CatalogConfig:
    """
    Apply the "a registration keeps its namespace" rule.

    :param config: Loaded configuration.
    :param stored: The stored registrations.
    :returns: *config* itself when nothing moved, else a copy in which
        each moved registration is disabled and an error is added.
    """
    namespaces = {
        registration.id: registration.namespace for registration in stored
    }
    sources: list[SourceRegistration] = []
    problems = list(config.problems)
    for source in config.sources:
        stored_namespace = namespaces.get(source.id, source.namespace)
        if stored_namespace == source.namespace:
            sources.append(source)
            continue
        frozen = _freeze_namespace(source, stored_namespace)
        sources.append(frozen)
        problems.append(
            ConfigProblem(
                Severity.ERROR,
                f"sources[{source.position}] ({source.id})",
                f"disabled: {frozen.config_error}",
            )
        )
    if len(problems) == len(config.problems):
        return config
    return replace(config, sources=tuple(sources), problems=tuple(problems))


def sync_registrations(
    provider: CatalogStoreProvider, config: CatalogConfig
) -> CatalogConfig | None:
    """
    Make stored registrations match the configuration.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :returns: The effective configuration (see :func:`effective_config`;
        use it instead of *config* from now on), or ``None`` if skipped
        because the file could not be loaded.
    """
    if config.file_status is not ConfigFileStatus.OK:
        return None
    with provider.unit_of_work() as store:
        # A system caller across the whole catalog: a registration may
        # be stored in a namespace that is no longer configured.
        everything = Visibility.internal(store.stored_namespaces())
        stored = store.list_registrations(visibility=everything)
        effective = effective_config(config, stored)
        store.sync_registrations(effective.registration_configs())
    return effective
