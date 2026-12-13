"""
The ``adriano check-config`` command.

Loads ``ADRIANO_CONFIG_FILE`` and prints the namespaces (with their
number of sources), the registrations (with their namespace), the
approval policy status, the RBAC roles, the sign-in mechanisms
(``oidc``, ``dev``, ``oidc+dev`` or ``unconfigured``) and every
problem. Needs no database. Exit code 0 without errors (warnings
allowed), 1 otherwise.

Public API: :func:`add_parser`, :func:`check_config`.
"""

import argparse
from typing import TextIO

from app.auth.status import auth_status
from app.catalog_config import CatalogConfig, SourceRegistration
from app.cli.common import EXIT_OK, EXIT_PROBLEMS
from app.composition import load_catalog
from app.config import Settings


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``check-config`` subcommand.

    :param commands: Subparsers action of the main parser.
    """
    commands.add_parser(
        "check-config", help="validate catalog.yaml and print its status"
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
        f"  {source.id} [{source.type or '?'}] "
        f"(namespace: {source.namespace}) {state}"
    )


def _print_namespaces(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the namespaces with the number of sources in each.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Namespaces ({len(config.namespaces)}):", file=out)
    for namespace in config.namespaces:
        count = sum(1 for s in config.sources if s.namespace == namespace.id)
        print(
            f"  {namespace.id}: {namespace.title} ({count} sources)", file=out
        )


def _print_config(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the configuration summary.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Configuration file: {config.path} ({config.file_status})", file=out)
    _print_namespaces(config, out)
    print(f"Registrations ({len(config.sources)}):", file=out)
    for source in config.sources:
        print(_describe_source(source), file=out)
    policy = config.policy
    detail = (
        f"{policy.policy.id} v{policy.policy.version}, "
        f"required={str(policy.policy.required).lower()}"
        if policy.policy is not None
        else policy.message
    )
    print(f"Approval policy: {policy.status} ({detail})", file=out)
    print(
        f"RBAC roles: {', '.join(sorted(config.rbac.roles)) or '-'}", file=out
    )
    print(f"Problems ({len(config.problems)}):", file=out)
    for problem in config.problems:
        print(
            f"  {problem.severity}: {problem.location}: {problem.message}",
            file=out,
        )


def check_config(settings: Settings, out: TextIO) -> int:
    """
    Run ``check-config``.

    :param settings: Application settings.
    :param out: Output stream.
    :returns: Exit code.
    """
    config = load_catalog(settings)
    _print_config(config, out)
    print(f"Authentication: {auth_status(settings)}", file=out)
    return EXIT_PROBLEMS if config.has_errors else EXIT_OK
