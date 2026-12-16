"""
Sync configured source registrations into storage, one namespace at a time.

Run at application startup and by the CLI before polling. Configured
registrations are inserted or updated (invalid ones disabled with their
``config_error``); stored registrations no longer configured are
disabled, never deleted (see
:meth:`app.storage.port.CatalogStore.sync_registrations`).

A sync works on one namespace (:func:`sync_namespace`) under that
namespace's sync lock, so a sync of one namespace never disables,
updates or takes over a registration of another.
:func:`sync_registrations` syncs every configured namespace, one unit
of work each, so no caller ever holds two sync locks. A namespace that
is no longer configured is not synced: its rows stay as they are, and
deny-by-default access hides them.

A registration keeps the namespace it was stored with. When the
configuration gives a stored registration another namespace, the sync
keeps the stored one and disables the registration (code
:attr:`~app.sources.port.ConfigErrorCode.NAMESPACE_CHANGED`): moving a
project means a new registration id. Its configuration error names
neither namespace, because the stored namespace's operators see it and
may not see the other; only the logged problem names both. The sync
works on the *effective*
configuration, in which such a registration is replaced by a disabled
one (stored namespace, no binding, no push tokens) and the problem is
reported, so the runtime agrees with the database. The stored
namespaces are read only for the ids the configuration lists, and read
again for the synced ids after the upsert: an id another namespace
stored in between was not written, and is frozen the same way. The
scope a namespace's sync returns carries the problems that concern
that namespace (:attr:`IngestScope.problems`): its registrations that
another namespace holds, and those it holds for another namespace.

The sync only runs when the configuration file was read and parsed: a
missing or unparseable file is a deployment problem that must not
disable every registration as a side effect.

Public API: :class:`IngestScope`, :func:`sync_namespace`,
:func:`sync_registrations`, :func:`effective_config`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from app.catalog_config import CatalogConfig, ConfigFileStatus, ConfigProblem
from app.domain.issues import Severity
from app.source_config import SourceRegistration, entry_location
from app.sources.port import ConfigErrorCode
from app.storage.port import CatalogStoreProvider

#: What to do about a registration whose namespace changed.
_NEW_ID_HINT = "give the registration a new id to move it"
#: The configuration error of a registration whose namespace changed.
_NAMESPACE_CHANGED = f"its namespace changed in catalog.yaml; {_NEW_ID_HINT}"


def _require_namespace(config: CatalogConfig, namespace: str) -> None:
    """
    Refuse a namespace that is not configured.

    :param config: Loaded configuration.
    :param namespace: The namespace id.
    :raises ValueError: If *namespace* is not configured (a configuration
        whose file did not load configures none).
    """
    if config.get_namespace(namespace) is None:
        raise ValueError(f"namespace {namespace!r} is not configured")


@dataclass(frozen=True, slots=True)
class IngestScope:
    """
    The registrations one ingest of a namespace works on.

    :func:`sync_namespace` returns it as stored; :meth:`of` selects it
    from an effective configuration.

    :param namespace: The namespace id.
    :param sources: Its registrations, in configuration order.
    :param problems: What the namespace's sync found (a registration
        frozen because it moved, or because another namespace holds
        its id); empty unless built by :func:`sync_namespace`. Log them
        with :func:`~app.catalog_config.log_config_problems`.
    :raises ValueError: If a registration names another namespace.
    """

    namespace: str
    sources: tuple[SourceRegistration, ...]
    problems: tuple[ConfigProblem, ...] = ()

    def __post_init__(self) -> None:
        """
        Refuse a registration of another namespace.

        :raises ValueError: If a registration names another namespace.
        """
        strays = sorted(
            s.id for s in self.sources if s.namespace != self.namespace
        )
        if strays:
            raise ValueError(
                f"registrations {strays} are not in namespace "
                f"{self.namespace!r}"
            )

    @classmethod
    def of(cls, config: CatalogConfig, namespace: str) -> IngestScope:
        """
        Select the registrations of one configured namespace.

        Pass the *effective* configuration (see :func:`effective_config`):
        a registration the file moved to another namespace then belongs
        to the namespace it is stored in, disabled.

        :param config: The effective configuration.
        :param namespace: The namespace id.
        :returns: The scope.
        :raises ValueError: If *namespace* is not configured.
        """
        _require_namespace(config, namespace)
        return cls(
            namespace,
            tuple(s for s in config.sources if s.namespace == namespace),
        )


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
        config_error=_NAMESPACE_CHANGED,
        config_error_code=ConfigErrorCode.NAMESPACE_CHANGED,
        push_tokens=(),
        binding=None,
    )


def effective_config(
    config: CatalogConfig, stored: Mapping[str, str]
) -> CatalogConfig:
    """
    Apply the "a registration keeps its namespace" rule.

    :param config: Loaded configuration.
    :param stored: Stored namespace by registration id.
    :returns: *config* itself when nothing moved, else a copy in which
        each moved registration is disabled and an error is added.
    """
    sources: list[SourceRegistration] = []
    problems = list(config.problems)
    for source in config.sources:
        stored_namespace = stored.get(source.id, source.namespace)
        if stored_namespace == source.namespace:
            sources.append(source)
            continue
        sources.append(_freeze_namespace(source, stored_namespace))
        problems.append(
            ConfigProblem(
                Severity.ERROR,
                entry_location("sources", source.position, source.id),
                f"disabled: namespace changed from {stored_namespace} to "
                f"{source.namespace}; {_NEW_ID_HINT}",
                stored_namespace,
                source.id,
            )
        )
    if len(problems) == len(config.problems):
        return config
    return replace(config, sources=tuple(sources), problems=tuple(problems))


def _sync_problems(
    config: CatalogConfig, effective: CatalogConfig, namespace: str
) -> tuple[ConfigProblem, ...]:
    """
    Select the problems a namespace's sync added that concern it.

    :param config: Loaded configuration.
    :param effective: Its effective configuration after the sync.
    :param namespace: The synced namespace.
    :returns: The problems of registrations configured in *namespace*
        or frozen into it.
    """
    configured = {s.id for s in config.sources if s.namespace == namespace}
    return tuple(
        p
        for p in effective.problems[len(config.problems) :]
        if p.namespace == namespace or p.source_id in configured
    )


def _sync(
    provider: CatalogStoreProvider, config: CatalogConfig, namespace: str
) -> tuple[CatalogConfig, IngestScope]:
    """
    Sync one namespace in a unit of work of its own.

    The upsert never takes over a row stored in another namespace, so
    an id another namespace stored after the first read is not written.
    The second read finds it, and it is frozen like a moved
    registration: every registration of the scope is then stored in
    *namespace*.

    :param provider: Storage provider.
    :param config: Loaded configuration (file status ``ok``).
    :param namespace: A configured namespace.
    :returns: The effective configuration and the namespace's scope,
        with the problems of this namespace the sync found.
    """
    with provider.unit_of_work() as store:
        stored = store.registration_namespaces([s.id for s in config.sources])
        effective = effective_config(config, stored)
        scope = IngestScope.of(effective, namespace)
        store.sync_registrations(
            namespace, [source.to_storage() for source in scope.sources]
        )
        written = store.registration_namespaces([s.id for s in scope.sources])
    effective = effective_config(effective, written)
    scope = replace(
        IngestScope.of(effective, namespace),
        problems=_sync_problems(config, effective, namespace),
    )
    return effective, scope


def sync_namespace(
    provider: CatalogStoreProvider, config: CatalogConfig, namespace: str
) -> IngestScope:
    """
    Make the stored registrations of one namespace match the config.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :param namespace: The namespace to sync.
    :returns: The namespace's scope, from the effective configuration
        (see :func:`effective_config`): every registration in it is
        stored in *namespace*; its :attr:`~IngestScope.problems` name
        what the sync froze.
    :raises ValueError: If *namespace* is not configured, before
        anything is read or written (a removed namespace is never
        synced; a configuration whose file did not load configures
        none).
    """
    _require_namespace(config, namespace)
    return _sync(provider, config, namespace)[1]


def sync_registrations(
    provider: CatalogStoreProvider, config: CatalogConfig
) -> CatalogConfig | None:
    """
    Sync every configured namespace, one unit of work each.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :returns: The effective configuration (see :func:`effective_config`;
        use it instead of *config* from now on), or ``None`` if skipped
        because the file could not be loaded.
    """
    if config.file_status is not ConfigFileStatus.OK:
        return None
    effective = config
    for namespace in config.namespaces:
        effective, _ = _sync(provider, config, namespace.id)
    return effective
