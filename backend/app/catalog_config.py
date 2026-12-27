"""
Load and validate ``catalog.yaml``.

The sections are approval policies, access grants, spaces and
sources.

The file (``ADRIANO_CONFIG_FILE``) is read once at startup; changes need
a restart. Validation never aborts the whole load:

- ``approval_policies`` declares the named approval policies (see
  :mod:`app.config_policies`). Every space names one; a space
  whose policy is missing or invalid still exists with
  :attr:`PolicyStatus.MISSING` / :attr:`PolicyStatus.INVALID` and a
  message. Neither is ever treated as "approval not required".
- A missing or empty ``spaces`` section is an error; invalid or
  duplicate space entries are reported and skipped (see
  :mod:`app.config_spaces`). A source entry whose ``space`` is
  missing or not configured is reported and skipped, like an entry
  without an id.
- An invalid ``sources`` entry becomes a *disabled* registration with a
  readable ``config_error``; the other registrations keep working. An
  entry without a usable ``id`` (or with a duplicate one) cannot be
  stored and is only reported. Type-specific settings are validated by
  the source type registry (:mod:`app.sources.registry`), i.e. at the
  adapter boundary. See :mod:`app.source_config`.
- ``access`` grants permissions on every space to IdP roles,
  ``spaces[].access`` on one space (see
  :mod:`app.config_access`). A missing block grants nothing; an
  invalid one is an error and grants nothing. ``public`` makes a
  space public in its own block only; in ``access`` it is an error
  and is ignored.
- A missing or unparseable file yields an empty configuration with
  :attr:`ConfigFileStatus.MISSING` / :attr:`ConfigFileStatus.INVALID`.

Every finding is a :class:`ConfigProblem` (``check-config`` exits
non-zero when one has error severity). It names the space and the
registration it concerns, if any, so the findings of one space's
ingest can be selected (:meth:`CatalogConfig.ingest_problems`).
Processes log them through :func:`log_config_problems`.

Secrets are referenced by environment variable **name** (for example
``push_tokens_env``, GitLab ``token_env``). Values are resolved from the
injected environment mapping, held as :class:`pydantic.SecretStr`, never
logged, never part of messages and never stored in the registration
``config``.
"""

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import yaml

from app.config_access import Grants, Permission, parse_grants
from app.config_policies import (
    PolicyConfig,
    parse_policies,
    warn_unused_policies,
)
from app.config_spaces import SpaceConfig, parse_spaces
from app.domain.approval import Policy, PolicyStatus
from app.domain.issues import Severity, has_errors
from app.source_config import (
    ConfigContext,
    ConfigProblem,
    SourceRegistration,
    entry_location,
    parse_sources,
)
from app.sources.registry import SourceTypeRegistry

logger = logging.getLogger(__name__)

__all__ = [
    "CatalogConfig",
    "ConfigFileStatus",
    "ConfigProblem",
    "Grants",
    "SpaceConfig",
    "Permission",
    "PolicyConfig",
    "SourceRegistration",
    "load_catalog_config",
    "parse_catalog_config",
]

_KNOWN_SECTIONS = ("approval_policies", "access", "spaces", "sources")


class ConfigFileStatus(StrEnum):
    """Whether the configuration file could be read and parsed."""

    OK = "ok"
    MISSING = "missing"
    INVALID = "invalid"


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogConfig:
    """
    The loaded configuration.

    :param path: Configuration file path as given.
    :param file_status: Whether the file was read and parsed.
    :param spaces: Spaces in configuration order, each with
        its resolved approval policy and its grants.
    :param sources: Registrations in configuration order.
    :param approval_policies: Valid approval policies in configuration
        order.
    :param access: The top-level grants, which every space's
        :attr:`~SpaceConfig.grants` already include.
    :param problems: All findings, in the order they were found.
    """

    path: str
    file_status: ConfigFileStatus
    spaces: tuple[SpaceConfig, ...] = ()
    sources: tuple[SourceRegistration, ...] = ()
    approval_policies: tuple[Policy, ...] = ()
    access: Grants = Grants()
    problems: tuple[ConfigProblem, ...] = ()

    @property
    def has_errors(self) -> bool:
        """
        Tell whether any problem has error severity.

        :returns: ``True`` if at least one error was found.
        """
        return has_errors(self.problems)

    def ingest_problems(self, space_id: str) -> tuple[ConfigProblem, ...]:
        """
        Select the findings that concern the ingest of one space.

        Push-token warnings are left out: an ingest runner holds no push
        tokens.

        :param space_id: Space id.
        :returns: The findings of the file as a whole and of the
            space, in the order they were found.
        """
        push_warnings = {
            (source.id, message)
            for source in self.sources
            for message in source.warnings
        }
        return tuple(
            p
            for p in self.problems
            if p.space in (None, space_id)
            and (p.source_id, p.message) not in push_warnings
        )

    def get_space(self, space_id: str) -> SpaceConfig | None:
        """
        Find a space by id.

        :param space_id: Space id.
        :returns: The space, or ``None``.
        """
        return next((n for n in self.spaces if n.id == space_id), None)

    def space_ids(self) -> frozenset[str]:
        """
        List the ids of the configured spaces.

        :returns: The ids.
        """
        return frozenset(space.id for space in self.spaces)

    def space_title(self, space_id: str) -> str:
        """
        Find the display title of a space.

        :param space_id: Space id.
        :returns: The title; the id itself for a space that is not
            configured (rows may outlive its configuration).
        """
        space = self.get_space(space_id)
        return space.title if space else space_id

    def policy_config_for(self, space_id: str) -> PolicyConfig:
        """
        Find the approval policy of a space, or why it has none.

        :param space_id: Space id.
        :returns: The space's policy status; missing for a space
            that is not configured.
        """
        space = self.get_space(space_id)
        if space is None:
            return PolicyConfig(
                PolicyStatus.MISSING,
                message=f"space {space_id!r} is not configured; "
                "decisions are refused",
            )
        return space.policy

    def policy_for(self, space_id: str) -> Policy | None:
        """
        Find the approval policy a space's ADRs are decided under.

        :param space_id: Space id.
        :returns: The policy, or ``None`` when it is missing or invalid
            or the space is not configured.
        """
        return self.policy_config_for(space_id).policy

    def policies(self) -> Mapping[str, Policy | None]:
        """
        Map every configured space to its approval policy.

        :returns: Space id to policy (``None`` when missing or
            invalid), in configuration order.
        """
        return {ns.id: ns.policy.policy for ns in self.spaces}

    def get_source(self, source_id: str) -> SourceRegistration | None:
        """
        Find a registration by id.

        :param source_id: Registration id.
        :returns: The registration, or ``None``.
        """
        return next((s for s in self.sources if s.id == source_id), None)


def _warn_empty_spaces(
    spaces: Iterable[SpaceConfig],
    sources: Iterable[SourceRegistration],
    ctx: ConfigContext,
) -> None:
    """
    Warn about spaces that no source registration uses.

    :param spaces: The configured spaces.
    :param sources: The stored registrations.
    :param ctx: Parse context.
    """
    used = {source.space for source in sources}
    for position, space in enumerate(spaces):
        if space.id not in used:
            ctx.warning(
                entry_location("spaces", position, space.id),
                "no source registration uses this space",
                space=space.id,
            )


def _check_sections(data: Mapping[str, object], ctx: ConfigContext) -> None:
    """
    Report unknown top-level sections; they are ignored.

    :param data: Top-level mapping.
    :param ctx: Parse context.
    """
    for key in data:
        if key not in _KNOWN_SECTIONS:
            ctx.warning(str(key), "unknown section is ignored")


def parse_catalog_config(
    data: Mapping[str, object],
    *,
    path: str,
    env: Mapping[str, str],
    registry: SourceTypeRegistry,
    base_dir: Path,
    push_tokens: bool = True,
) -> CatalogConfig:
    """
    Validate an already parsed configuration mapping.

    :param data: Top-level YAML mapping.
    :param path: Configuration file path (for reporting).
    :param env: Environment used to resolve secret env var names.
    :param registry: Source type registry.
    :param base_dir: Directory for relative paths in source settings.
    :param push_tokens: ``False`` resolves no push token: their env
        vars are never read.
    :returns: The configuration with all problems found.
    """
    ctx = ConfigContext(
        env=env, registry=registry, base_dir=base_dir, push_tokens=push_tokens
    )
    _check_sections(data, ctx)
    policies = parse_policies(data.get("approval_policies"), ctx)
    access = parse_grants(data.get("access"), "access", ctx, space=None)
    spaces = parse_spaces(data.get("spaces"), ctx, policies, access)
    sources = parse_sources(data.get("sources"), ctx, [ns.id for ns in spaces])
    _warn_empty_spaces(spaces, sources, ctx)
    warn_unused_policies(policies, (ns.policy for ns in spaces), ctx)
    return CatalogConfig(
        path=path,
        file_status=ConfigFileStatus.OK,
        spaces=spaces,
        sources=sources,
        approval_policies=tuple(policies.policies.values()),
        access=access,
        problems=tuple(ctx.problems),
    )


def _unloaded(
    path: str, status: ConfigFileStatus, message: str
) -> CatalogConfig:
    """
    Build the configuration of an unreadable file.

    :param path: Configuration file path.
    :param status: Missing or invalid.
    :param message: Readable reason.
    :returns: An empty configuration: no space and no policy.
    """
    return CatalogConfig(
        path=path,
        file_status=status,
        problems=(ConfigProblem(Severity.ERROR, path, message),),
    )


def _read_yaml(path: Path) -> object:
    """
    Read and parse the YAML file.

    :param path: File path.
    :returns: The parsed document (``{}`` for an empty file).
    :raises OSError: If the file cannot be read.
    :raises UnicodeDecodeError: If it is not UTF-8.
    :raises yaml.YAMLError: If it is not valid YAML.
    """
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {} if data is None else data


def load_catalog_config(
    path: str | Path,
    *,
    env: Mapping[str, str],
    registry: SourceTypeRegistry,
    push_tokens: bool = True,
) -> CatalogConfig:
    """
    Load and validate ``catalog.yaml``. Never raises for bad content.

    :param path: Configuration file path.
    :param env: Environment used to resolve secret env var names.
    :param registry: Source type registry.
    :param push_tokens: ``False`` resolves no push token: their env
        vars are never read.
    :returns: The configuration with all problems found.
    """
    file_path = Path(path)
    shown = str(path)
    try:
        data = _read_yaml(file_path)
    except FileNotFoundError:
        return _unloaded(
            shown,
            ConfigFileStatus.MISSING,
            f"configuration file {shown} not found; copy "
            f"catalog.example.yaml or set ADRIANO_CONFIG_FILE",
        )
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return _unloaded(
            shown,
            ConfigFileStatus.INVALID,
            f"cannot read {shown}: {exc}",
        )
    if not isinstance(data, dict):
        return _unloaded(
            shown, ConfigFileStatus.INVALID, "top level must be a mapping"
        )
    return parse_catalog_config(
        data,
        path=shown,
        env=env,
        registry=registry,
        base_dir=file_path.resolve().parent,
        push_tokens=push_tokens,
    )


def log_config_problems(problems: Iterable[ConfigProblem]) -> None:
    """
    Log configuration findings: errors at ERROR, the rest at WARNING.

    The one way findings reach the log: the file's
    (:func:`app.composition.log_problems`) and what a space's sync
    found (:attr:`app.services.registrations.IngestScope.problems`).
    Messages are secret-free.

    :param problems: The findings, logged in order.
    """
    for problem in problems:
        level = (
            logging.ERROR
            if problem.severity is Severity.ERROR
            else logging.WARNING
        )
        logger.log(
            level, "catalog config %s: %s", problem.location, problem.message
        )
