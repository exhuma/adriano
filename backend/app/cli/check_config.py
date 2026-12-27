"""
The ``adriano check-config`` command.

Loads ``ADRIANO_CONFIG_FILE`` and prints the spaces (with their
number of sources, their approval policy, the roles granted each
permission on them, top-level grants included, and whether they are
public), the top-level access
grants, the approval policies, the registrations (with their
space) and every problem. Needs no database. Exit code 0
without errors (warnings allowed), 1 otherwise.

``--space X`` checks what a runner of space ``X`` needs: its
registrations, and for each whether every environment variable its
source reads is set (names only, never values). Push-token warnings
and the problems of other spaces are left out. Exit code 1 when
the catalog file did not load or ``X`` is not configured (phrased by
:func:`app.cli.common.resolve_space`), a problem it prints has
error severity, or an enabled pollable registration of ``X`` lacks a
secret.
"""

import argparse
import os
from collections.abc import Mapping, Sequence
from typing import TextIO

from app.catalog_config import (
    CatalogConfig,
    ConfigProblem,
    Grants,
    PolicyConfig,
    SourceRegistration,
    SpaceConfig,
)
from app.cli.common import EXIT_OK, EXIT_PROBLEMS, resolve_space
from app.composition import load_catalog
from app.config import Settings
from app.domain.approval import Policy
from app.domain.issues import has_errors


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``check-config`` subcommand.

    :param commands: Subparsers action of the main parser.
    """
    parser = commands.add_parser(
        "check-config", help="validate catalog.yaml and print its status"
    )
    parser.add_argument(
        "--space",
        metavar="ID",
        help="check what a runner of this space needs",
    )


def _describe_source(source: SourceRegistration) -> str:
    """
    Phrase one registration for the console.

    :param source: The registration.
    :returns: One line.
    """
    if not source.enabled:
        state = f"DISABLED: {source.config_error}"
    else:
        intake = ", ".join(sorted(source.intake))
        state = f"enabled (intake: {intake}; ref: {source.published_ref})"
    return (
        f"  {source.id} [{source.type or '?'}] (space: {source.space}) {state}"
    )


def _describe_policy(policy: Policy) -> str:
    """
    Phrase one approval policy for the console.

    :param policy: The policy.
    :returns: Its id, version and whether approval is required.
    """
    required = str(policy.required).lower()
    return f"{policy.id} v{policy.version}, required={required}"


def _describe_space_policy(policy: PolicyConfig) -> str:
    """
    Phrase a space's approval policy, or why it has none.

    :param policy: The space's policy status.
    :returns: The policy id and version, or the status (the reason is
        listed with the problems).
    """
    if policy.policy is not None:
        return f"{policy.policy.id} v{policy.policy.version}"
    return f"{policy.status.upper()}, see the problems"


def _describe_grants(grants: Grants) -> str:
    """
    Phrase the roles granted each permission.

    :param grants: The grants.
    :returns: ``read: <roles>; operate: <roles>`` (``-`` for none).
    """
    read = ", ".join(sorted(grants.read)) or "-"
    operate = ", ".join(sorted(grants.operate)) or "-"
    return f"read: {read}; operate: {operate}"


def _describe_space(config: CatalogConfig, ns: SpaceConfig) -> str:
    """
    Phrase one space for the console.

    :param config: Loaded configuration.
    :param ns: The space.
    :returns: A line with its sources count and approval policy, and
        an indented line with its grants and whether it is public.
    """
    count = sum(1 for s in config.sources if s.space == ns.id)
    policy = _describe_space_policy(ns.policy)
    public = str(ns.grants.public).lower()
    return (
        f"  {ns.id}: {ns.title} ({count} sources; policy: {policy})\n"
        f"    access: {_describe_grants(ns.grants)}; public={public}"
    )


def _print_spaces(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the spaces with their sources count, policy and grants.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Spaces ({len(config.spaces)}):", file=out)
    for space in config.spaces:
        print(_describe_space(config, space), file=out)
    print(
        f"Access on every space: {_describe_grants(config.access)}",
        file=out,
    )


def _print_policies(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the valid approval policies.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Approval policies ({len(config.approval_policies)}):", file=out)
    for policy in config.approval_policies:
        print(f"  {_describe_policy(policy)}", file=out)


def _print_file(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the configuration file and whether it loaded.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Configuration file: {config.path} ({config.file_status})", file=out)


def _print_registrations(
    sources: Sequence[SourceRegistration],
    out: TextIO,
    env: Mapping[str, str] | None = None,
) -> None:
    """
    Print registrations, each with its secrets when *env* is given.

    :param sources: The registrations.
    :param out: Output stream.
    :param env: Environment to check the secrets in, if any.
    """
    print(f"Registrations ({len(sources)}):", file=out)
    for source in sources:
        print(_describe_source(source), file=out)
        if env is not None:
            print(_describe_secrets(source, env), file=out)


def _print_problems(problems: Sequence[ConfigProblem], out: TextIO) -> None:
    """
    Print configuration problems.

    :param problems: The findings.
    :param out: Output stream.
    """
    print(f"Problems ({len(problems)}):", file=out)
    for problem in problems:
        print(
            f"  {problem.severity}: {problem.location}: {problem.message}",
            file=out,
        )


def _print_config(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the configuration summary.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    _print_file(config, out)
    _print_spaces(config, out)
    _print_policies(config, out)
    _print_registrations(config.sources, out)
    _print_problems(config.problems, out)


def _missing_env(
    source: SourceRegistration, env: Mapping[str, str]
) -> tuple[str, ...]:
    """
    List the environment variables a registration reads but lacks.

    :param source: The registration.
    :param env: Environment to check.
    :returns: Names of the unset or empty variables.
    """
    if source.binding is None:
        return ()
    return tuple(n for n in source.binding.required_env if not env.get(n))


def _describe_secrets(
    source: SourceRegistration, env: Mapping[str, str]
) -> str:
    """
    Phrase whether the variables a registration reads are set.

    :param source: The registration.
    :param env: Environment to check.
    :returns: An indented line (names only, never values).
    """
    names = source.binding.required_env if source.binding else ()
    if not names:
        return "    secrets: none needed"
    missing = _missing_env(source, env)
    return "    secrets: " + ", ".join(
        f"{name} ({'NOT SET' if name in missing else 'set'})" for name in names
    )


def _check_space(
    settings: Settings, space: str, out: TextIO, env: Mapping[str, str]
) -> int:
    """
    Run ``check-config --space``.

    :param settings: Application settings.
    :param space: The runner's space.
    :param out: Output stream.
    :param env: Environment to check the secrets in.
    :returns: Exit code.
    """
    config = load_catalog(settings)
    found = resolve_space(config, space)
    if found is None:
        return EXIT_PROBLEMS
    sources = [s for s in config.sources if s.space == space]
    problems = config.ingest_problems(space)
    _print_file(config, out)
    print(f"Space: {space} ({found.title})", file=out)
    _print_registrations(sources, out, env)
    _print_problems(problems, out)
    missing = [s for s in sources if s.pollable and _missing_env(s, env)]
    return EXIT_PROBLEMS if has_errors(problems) or missing else EXIT_OK


def check_config(
    settings: Settings, out: TextIO, space: str | None = None
) -> int:
    """
    Run ``check-config``.

    :param settings: Application settings.
    :param out: Output stream.
    :param space: Check what a runner of this space needs
        instead of printing the whole configuration.
    :returns: Exit code.
    """
    if space is not None:
        return _check_space(settings, space, out, os.environ)
    config = load_catalog(settings)
    _print_config(config, out)
    return EXIT_PROBLEMS if config.has_errors else EXIT_OK
