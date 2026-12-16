"""
Load and validate ``catalog.yaml``.

The sections are approval policies, access grants, namespaces and
sources.

The file (``ADRIANO_CONFIG_FILE``) is read once at startup; changes need
a restart. Validation never aborts the whole load:

- ``approval_policies`` declares the named approval policies (see
  :mod:`app.config_policies`). Every namespace names one; a namespace
  whose policy is missing or invalid still exists with
  :attr:`PolicyStatus.MISSING` / :attr:`PolicyStatus.INVALID` and a
  message. Neither is ever treated as "approval not required".
- A missing or empty ``namespaces`` section is an error; invalid or
  duplicate namespace entries are reported and skipped (see
  :mod:`app.config_namespaces`). A source entry whose ``namespace`` is
  missing or not configured is reported and skipped, like an entry
  without an id.
- An invalid ``sources`` entry becomes a *disabled* registration with a
  readable ``config_error``; the other registrations keep working. An
  entry without a usable ``id`` (or with a duplicate one) cannot be
  stored and is only reported. Type-specific settings are validated by
  the source type registry (:mod:`app.sources.registry`), i.e. at the
  adapter boundary. See :mod:`app.source_config`.
- ``access`` grants permissions on every namespace to IdP roles,
  ``namespaces[].access`` on one namespace (see
  :mod:`app.config_access`). A missing block grants nothing; an
  invalid one is an error and grants nothing. ``public`` makes a
  namespace public in its own block only; in ``access`` it is an error
  and is ignored.
- The former top-level ``approval_policy`` and ``rbac`` sections are
  errors that name their replacements, and they are ignored.
- A missing or unparseable file yields an empty configuration with
  :attr:`ConfigFileStatus.MISSING` / :attr:`ConfigFileStatus.INVALID`.

Every finding is a :class:`ConfigProblem` (``check-config`` exits
non-zero when one has error severity). It names the namespace and the
registration it concerns, if any, so the findings of one namespace's
ingest can be selected (:meth:`CatalogConfig.ingest_problems`).
Processes log them through :func:`log_config_problems`.

Secrets are referenced by environment variable **name** (for example
``push_tokens_env``, GitLab ``token_env``). Values are resolved from the
injected environment mapping, held as :class:`pydantic.SecretStr`, never
logged, never part of messages and never stored in the registration
``config``.

Public API: :class:`ConfigFileStatus`, :class:`CatalogConfig`,
:func:`load_catalog_config`, :func:`parse_catalog_config`,
:func:`log_config_problems`, re-exported
from :mod:`app.config_access`: :class:`Grants`, :class:`Permission`,
from :mod:`app.config_namespaces`: :class:`NamespaceConfig`, from
:mod:`app.config_policies`: :class:`PolicyConfig`, and from
:mod:`app.source_config`: :class:`ConfigProblem`,
:class:`SourceRegistration`.
"""

import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import yaml

from app.config_access import Grants, Permission, parse_grants
from app.config_namespaces import NamespaceConfig, parse_namespaces
from app.config_policies import (
    PolicyConfig,
    parse_policies,
    warn_unused_policies,
)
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
    "NamespaceConfig",
    "Permission",
    "PolicyConfig",
    "SourceRegistration",
    "load_catalog_config",
    "parse_catalog_config",
]

_KNOWN_SECTIONS = ("approval_policies", "access", "namespaces", "sources")

#: Former sections, each with the message that names its replacement.
_REPLACED_SECTIONS = {
    "approval_policy": "`approval_policy` was replaced by "
    "`approval_policies` and `namespaces[].approval_policy`; it is ignored",
    "rbac": "`rbac` was replaced by `access` and `namespaces[].access`; "
    "it is ignored",
}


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
    :param namespaces: Namespaces in configuration order, each with
        its resolved approval policy and its grants.
    :param sources: Registrations in configuration order.
    :param approval_policies: Valid approval policies in configuration
        order.
    :param access: The top-level grants, which every namespace's
        :attr:`~NamespaceConfig.grants` already include.
    :param problems: All findings, in the order they were found.
    """

    path: str
    file_status: ConfigFileStatus
    namespaces: tuple[NamespaceConfig, ...] = ()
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

    def ingest_problems(self, namespace_id: str) -> tuple[ConfigProblem, ...]:
        """
        Select the findings that concern the ingest of one namespace.

        Push-token warnings are left out: an ingest runner holds no push
        tokens.

        :param namespace_id: Namespace id.
        :returns: The findings of the file as a whole and of the
            namespace, in the order they were found.
        """
        push_warnings = {
            (source.id, message)
            for source in self.sources
            for message in source.warnings
        }
        return tuple(
            p
            for p in self.problems
            if p.namespace in (None, namespace_id)
            and (p.source_id, p.message) not in push_warnings
        )

    def get_namespace(self, namespace_id: str) -> NamespaceConfig | None:
        """
        Find a namespace by id.

        :param namespace_id: Namespace id.
        :returns: The namespace, or ``None``.
        """
        return next((n for n in self.namespaces if n.id == namespace_id), None)

    def namespace_ids(self) -> frozenset[str]:
        """
        List the ids of the configured namespaces.

        :returns: The ids.
        """
        return frozenset(namespace.id for namespace in self.namespaces)

    def namespace_title(self, namespace_id: str) -> str:
        """
        Find the display title of a namespace.

        :param namespace_id: Namespace id.
        :returns: The title; the id itself for a namespace that is not
            configured (rows may outlive its configuration).
        """
        namespace = self.get_namespace(namespace_id)
        return namespace.title if namespace else namespace_id

    def policy_config_for(self, namespace_id: str) -> PolicyConfig:
        """
        Find the approval policy of a namespace, or why it has none.

        :param namespace_id: Namespace id.
        :returns: The namespace's policy status; missing for a namespace
            that is not configured.
        """
        namespace = self.get_namespace(namespace_id)
        if namespace is None:
            return PolicyConfig(
                PolicyStatus.MISSING,
                message=f"namespace {namespace_id!r} is not configured; "
                "decisions are refused",
            )
        return namespace.policy

    def policy_for(self, namespace_id: str) -> Policy | None:
        """
        Find the approval policy a namespace's ADRs are decided under.

        :param namespace_id: Namespace id.
        :returns: The policy, or ``None`` when it is missing or invalid
            or the namespace is not configured.
        """
        return self.policy_config_for(namespace_id).policy

    def policies(self) -> Mapping[str, Policy | None]:
        """
        Map every configured namespace to its approval policy.

        :returns: Namespace id to policy (``None`` when missing or
            invalid), in configuration order.
        """
        return {ns.id: ns.policy.policy for ns in self.namespaces}

    def get_source(self, source_id: str) -> SourceRegistration | None:
        """
        Find a registration by id.

        :param source_id: Registration id.
        :returns: The registration, or ``None``.
        """
        return next((s for s in self.sources if s.id == source_id), None)


def _warn_empty_namespaces(
    namespaces: Iterable[NamespaceConfig],
    sources: Iterable[SourceRegistration],
    ctx: ConfigContext,
) -> None:
    """
    Warn about namespaces that no source registration uses.

    :param namespaces: The configured namespaces.
    :param sources: The stored registrations.
    :param ctx: Parse context.
    """
    used = {source.namespace for source in sources}
    for position, namespace in enumerate(namespaces):
        if namespace.id not in used:
            ctx.warning(
                entry_location("namespaces", position, namespace.id),
                "no source registration uses this namespace",
                namespace=namespace.id,
            )


def _check_sections(data: Mapping[str, object], ctx: ConfigContext) -> None:
    """
    Report replaced and unknown top-level sections; both are ignored.

    :param data: Top-level mapping.
    :param ctx: Parse context.
    """
    for key in data:
        replaced = _REPLACED_SECTIONS.get(str(key))
        if replaced is not None:
            ctx.error(str(key), replaced)
        elif key not in _KNOWN_SECTIONS:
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
    access = parse_grants(data.get("access"), "access", ctx, namespace=None)
    namespaces = parse_namespaces(data.get("namespaces"), ctx, policies, access)
    sources = parse_sources(
        data.get("sources"), ctx, [ns.id for ns in namespaces]
    )
    _warn_empty_namespaces(namespaces, sources, ctx)
    warn_unused_policies(policies, (ns.policy for ns in namespaces), ctx)
    return CatalogConfig(
        path=path,
        file_status=ConfigFileStatus.OK,
        namespaces=namespaces,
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
    :returns: An empty configuration: no namespace and no policy.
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
    (:func:`app.composition.log_problems`) and what a namespace's sync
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
