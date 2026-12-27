"""
Sync configured source registrations into storage, one space at a time.

Run at application startup and by the CLI before polling. Configured
registrations are inserted or updated (invalid ones disabled with their
``config_error``); stored registrations no longer configured are
disabled, never deleted (see
:meth:`app.storage.port.CatalogStore.sync_registrations`).

A sync works on one space (:func:`sync_space`) under that
space's sync lock, so a sync of one space never disables,
updates or takes over a registration of another.
:func:`sync_registrations` syncs every configured space, one unit
of work each, so no caller ever holds two sync locks. A space that
is no longer configured is not synced: its rows stay as they are, and
deny-by-default access hides them.

A registration keeps the space it was stored with. When the
configuration gives a stored registration another space, the sync
keeps the stored one and disables the registration (code
:attr:`~app.sources.port.ConfigErrorCode.SPACE_CHANGED`): moving a
project means a new registration id. Its configuration error names
neither space, because the stored space's operators see it and
may not see the other; only the logged problem names both. The sync
works on the *effective*
configuration, in which such a registration is replaced by a disabled
one (stored space, no binding, no push tokens) and the problem is
reported, so the runtime agrees with the database. The stored
spaces are read only for the ids the configuration lists, and read
again for the synced ids after the upsert: an id another space
stored in between was not written, and is frozen the same way. The
scope a space's sync returns carries the problems that concern
that space (:attr:`IngestScope.problems`): its registrations that
another space holds, and those it holds for another space.

The sync only runs when the configuration file was read and parsed: a
missing or unparseable file is a deployment problem that must not
disable every registration as a side effect.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from app.catalog_config import CatalogConfig, ConfigFileStatus, ConfigProblem
from app.domain.issues import Severity
from app.source_config import SourceRegistration, entry_location
from app.sources.port import ConfigErrorCode
from app.storage.port import CatalogStoreProvider

#: What to do about a registration whose space changed.
_NEW_ID_HINT = "give the registration a new id to move it"
#: The configuration error of a registration whose space changed.
_SPACE_CHANGED = f"its space changed in catalog.yaml; {_NEW_ID_HINT}"


def _require_space(config: CatalogConfig, space: str) -> None:
    """
    Refuse a space that is not configured.

    :param config: Loaded configuration.
    :param space: The space id.
    :raises ValueError: If *space* is not configured (a configuration
        whose file did not load configures none).
    """
    if config.get_space(space) is None:
        raise ValueError(f"space {space!r} is not configured")


@dataclass(frozen=True, slots=True)
class IngestScope:
    """
    The registrations one ingest of a space works on.

    :func:`sync_space` returns it as stored; :meth:`of` selects it
    from an effective configuration.

    :param space: The space id.
    :param sources: Its registrations, in configuration order.
    :param problems: What the space's sync found (a registration
        frozen because it moved, or because another space holds
        its id); empty unless built by :func:`sync_space`. Log them
        with :func:`~app.catalog_config.log_config_problems`.
    :raises ValueError: If a registration names another space.
    """

    space: str
    sources: tuple[SourceRegistration, ...]
    problems: tuple[ConfigProblem, ...] = ()

    def __post_init__(self) -> None:
        """
        Refuse a registration of another space.

        :raises ValueError: If a registration names another space.
        """
        strays = sorted(s.id for s in self.sources if s.space != self.space)
        if strays:
            raise ValueError(
                f"registrations {strays} are not in space {self.space!r}"
            )

    @classmethod
    def of(cls, config: CatalogConfig, space: str) -> IngestScope:
        """
        Select the registrations of one configured space.

        Pass the *effective* configuration (see :func:`effective_config`):
        a registration the file moved to another space then belongs
        to the space it is stored in, disabled.

        :param config: The effective configuration.
        :param space: The space id.
        :returns: The scope.
        :raises ValueError: If *space* is not configured.
        """
        _require_space(config, space)
        return cls(
            space,
            tuple(s for s in config.sources if s.space == space),
        )


def _freeze_space(
    source: SourceRegistration, stored_space: str
) -> SourceRegistration:
    """
    Replace a registration moved to another space by a disabled one.

    :param source: The configured registration.
    :param stored_space: The space it is stored with.
    :returns: A disabled registration in the stored space.
    """
    return replace(
        source,
        space=stored_space,
        enabled=False,
        config_error=_SPACE_CHANGED,
        config_error_code=ConfigErrorCode.SPACE_CHANGED,
        push_tokens=(),
        binding=None,
    )


def effective_config(
    config: CatalogConfig, stored: Mapping[str, str]
) -> CatalogConfig:
    """
    Apply the "a registration keeps its space" rule.

    :param config: Loaded configuration.
    :param stored: Stored space by registration id.
    :returns: *config* itself when nothing moved, else a copy in which
        each moved registration is disabled and an error is added.
    """
    sources: list[SourceRegistration] = []
    problems = list(config.problems)
    for source in config.sources:
        stored_space = stored.get(source.id, source.space)
        if stored_space == source.space:
            sources.append(source)
            continue
        sources.append(_freeze_space(source, stored_space))
        problems.append(
            ConfigProblem(
                Severity.ERROR,
                entry_location("sources", source.position, source.id),
                f"disabled: space changed from {stored_space} to "
                f"{source.space}; {_NEW_ID_HINT}",
                stored_space,
                source.id,
            )
        )
    if len(problems) == len(config.problems):
        return config
    return replace(config, sources=tuple(sources), problems=tuple(problems))


def _sync_problems(
    config: CatalogConfig, effective: CatalogConfig, space: str
) -> tuple[ConfigProblem, ...]:
    """
    Select the problems a space's sync added that concern it.

    :param config: Loaded configuration.
    :param effective: Its effective configuration after the sync.
    :param space: The synced space.
    :returns: The problems of registrations configured in *space*
        or frozen into it.
    """
    configured = {s.id for s in config.sources if s.space == space}
    return tuple(
        p
        for p in effective.problems[len(config.problems) :]
        if p.space == space or p.source_id in configured
    )


def _sync(
    provider: CatalogStoreProvider, config: CatalogConfig, space: str
) -> tuple[CatalogConfig, IngestScope]:
    """
    Sync one space in a unit of work of its own.

    The upsert never takes over a row stored in another space, so
    an id another space stored after the first read is not written.
    The second read finds it, and it is frozen like a moved
    registration: every registration of the scope is then stored in
    *space*.

    :param provider: Storage provider.
    :param config: Loaded configuration (file status ``ok``).
    :param space: A configured space.
    :returns: The effective configuration and the space's scope,
        with the problems of this space the sync found.
    """
    with provider.unit_of_work() as store:
        stored = store.registration_spaces([s.id for s in config.sources])
        effective = effective_config(config, stored)
        scope = IngestScope.of(effective, space)
        store.sync_registrations(
            space, [source.to_storage() for source in scope.sources]
        )
        written = store.registration_spaces([s.id for s in scope.sources])
    effective = effective_config(effective, written)
    scope = replace(
        IngestScope.of(effective, space),
        problems=_sync_problems(config, effective, space),
    )
    return effective, scope


def sync_space(
    provider: CatalogStoreProvider, config: CatalogConfig, space: str
) -> IngestScope:
    """
    Make the stored registrations of one space match the config.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :param space: The space to sync.
    :returns: The space's scope, from the effective configuration
        (see :func:`effective_config`): every registration in it is
        stored in *space*; its :attr:`~IngestScope.problems` name
        what the sync froze.
    :raises ValueError: If *space* is not configured, before
        anything is read or written (a removed space is never
        synced; a configuration whose file did not load configures
        none).
    """
    _require_space(config, space)
    return _sync(provider, config, space)[1]


def sync_registrations(
    provider: CatalogStoreProvider, config: CatalogConfig
) -> CatalogConfig | None:
    """
    Sync every configured space, one unit of work each.

    :param provider: Storage provider.
    :param config: Loaded configuration.
    :returns: The effective configuration (see :func:`effective_config`;
        use it instead of *config* from now on), or ``None`` if skipped
        because the file could not be loaded.
    """
    if config.file_status is not ConfigFileStatus.OK:
        return None
    effective = config
    for space in config.spaces:
        effective, _ = _sync(provider, config, space.id)
    return effective
