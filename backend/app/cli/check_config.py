"""
The ``adriano check-config`` command.

Loads ``ADRIANO_CONFIG_FILE`` and prints the namespaces (with their
number of sources, their approval policy, the roles granted each
permission on them, top-level grants included, and whether they are
public), the top-level access
grants, the approval policies, the registrations (with their
namespace), the sign-in mechanisms (``oidc``, ``dev``, ``oidc+dev`` or
``unconfigured``) and every problem. Needs no database. Exit code 0
without errors (warnings allowed), 1 otherwise.

Public API: :func:`add_parser`, :func:`check_config`.
"""

import argparse
from typing import TextIO

from app.auth.status import auth_status
from app.catalog_config import (
    CatalogConfig,
    Grants,
    NamespaceConfig,
    PolicyConfig,
    SourceRegistration,
)
from app.cli.common import EXIT_OK, EXIT_PROBLEMS
from app.composition import load_catalog
from app.config import Settings
from app.domain.approval import Policy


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


def _describe_policy(policy: Policy) -> str:
    """
    Phrase one approval policy for the console.

    :param policy: The policy.
    :returns: Its id, version and whether approval is required.
    """
    required = str(policy.required).lower()
    return f"{policy.id} v{policy.version}, required={required}"


def _describe_namespace_policy(policy: PolicyConfig) -> str:
    """
    Phrase a namespace's approval policy, or why it has none.

    :param policy: The namespace's policy status.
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


def _describe_namespace(config: CatalogConfig, ns: NamespaceConfig) -> str:
    """
    Phrase one namespace for the console.

    :param config: Loaded configuration.
    :param ns: The namespace.
    :returns: A line with its sources count and approval policy, and
        an indented line with its grants and whether it is public.
    """
    count = sum(1 for s in config.sources if s.namespace == ns.id)
    policy = _describe_namespace_policy(ns.policy)
    public = str(ns.grants.public).lower()
    return (
        f"  {ns.id}: {ns.title} ({count} sources; policy: {policy})\n"
        f"    access: {_describe_grants(ns.grants)}; public={public}"
    )


def _print_namespaces(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the namespaces with their sources count, policy and grants.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Namespaces ({len(config.namespaces)}):", file=out)
    for namespace in config.namespaces:
        print(_describe_namespace(config, namespace), file=out)
    print(
        f"Access on every namespace: {_describe_grants(config.access)}",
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


def _print_config(config: CatalogConfig, out: TextIO) -> None:
    """
    Print the configuration summary.

    :param config: Loaded configuration.
    :param out: Output stream.
    """
    print(f"Configuration file: {config.path} ({config.file_status})", file=out)
    _print_namespaces(config, out)
    _print_policies(config, out)
    print(f"Registrations ({len(config.sources)}):", file=out)
    for source in config.sources:
        print(_describe_source(source), file=out)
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
