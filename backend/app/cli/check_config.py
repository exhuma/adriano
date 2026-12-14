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

``--namespace X`` checks what a runner of namespace ``X`` needs: its
registrations, and for each whether every environment variable its
source reads is set (names only, never values). Push-token warnings
and the problems of other namespaces are left out. Exit code 1 when
``X`` is not configured, a problem it prints has error severity, or an
enabled pollable registration of ``X`` lacks a secret.

Public API: :func:`add_parser`, :func:`check_config`.
"""

import argparse
import os
import re
import sys
from collections.abc import Mapping
from typing import TextIO

from app.auth.status import auth_status
from app.catalog_config import (
    CatalogConfig,
    ConfigProblem,
    Grants,
    NamespaceConfig,
    PolicyConfig,
    SourceRegistration,
)
from app.cli.common import EXIT_OK, EXIT_PROBLEMS
from app.composition import load_catalog
from app.config import Settings
from app.domain.approval import Policy
from app.domain.issues import Severity


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``check-config`` subcommand.

    :param commands: Subparsers action of the main parser.
    """
    parser = commands.add_parser(
        "check-config", help="validate catalog.yaml and print its status"
    )
    parser.add_argument(
        "--namespace",
        metavar="ID",
        help="check what a runner of this namespace needs",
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


def _problem_namespace(
    problem: ConfigProblem, config: CatalogConfig
) -> str | None:
    """
    Find the namespace a problem is about.

    :param problem: The finding.
    :param config: Loaded configuration.
    :returns: The namespace id, or ``None`` when it concerns the file
        as a whole or cannot be attributed.
    """
    found = re.match(r"sources\[(\d+)\]", problem.location)
    if found:
        position = int(found.group(1))
        return next(
            (s.namespace for s in config.sources if s.position == position),
            None,
        )
    found = re.match(r"namespaces\[\d+\] \(([^)]+)\)", problem.location)
    return found.group(1) if found else None


def _runner_problems(
    config: CatalogConfig, namespace: str
) -> list[ConfigProblem]:
    """
    Select the findings that matter to a runner of one namespace.

    :param config: Loaded configuration.
    :param namespace: The runner's namespace.
    :returns: Findings of the file and of this namespace, without
        push-token warnings (a runner holds no push tokens).
    """
    push_warnings = {
        (f"sources[{s.position}] ({s.id})", message)
        for s in config.sources
        for message in s.warnings
    }
    return [
        p
        for p in config.problems
        if (p.location, p.message) not in push_warnings
        and _problem_namespace(p, config) in (None, namespace)
    ]


def _check_namespace(
    settings: Settings, namespace: str, out: TextIO, env: Mapping[str, str]
) -> int:
    """
    Run ``check-config --namespace``.

    :param settings: Application settings.
    :param namespace: The runner's namespace.
    :param out: Output stream.
    :param env: Environment to check the secrets in.
    :returns: Exit code.
    """
    config = load_catalog(settings)
    known = {ns.id: ns for ns in config.namespaces}
    if namespace not in known:
        listed = ", ".join(sorted(known)) or "none"
        print(
            f"error: namespace {namespace} is not configured "
            f"(configured: {listed})",
            file=sys.stderr,
        )
        return EXIT_PROBLEMS
    sources = [s for s in config.sources if s.namespace == namespace]
    print(f"Configuration file: {config.path} ({config.file_status})", file=out)
    print(f"Namespace: {namespace} ({known[namespace].title})", file=out)
    print(f"Registrations ({len(sources)}):", file=out)
    for source in sources:
        print(_describe_source(source), file=out)
        print(_describe_secrets(source, env), file=out)
    problems = _runner_problems(config, namespace)
    print(f"Problems ({len(problems)}):", file=out)
    for problem in problems:
        print(
            f"  {problem.severity}: {problem.location}: {problem.message}",
            file=out,
        )
    failed = any(p.severity is Severity.ERROR for p in problems)
    missing = [s for s in sources if s.pollable and _missing_env(s, env)]
    return EXIT_PROBLEMS if failed or missing else EXIT_OK


def check_config(
    settings: Settings, out: TextIO, namespace: str | None = None
) -> int:
    """
    Run ``check-config``.

    :param settings: Application settings.
    :param out: Output stream.
    :param namespace: Check what a runner of this namespace needs
        instead of printing the whole configuration.
    :returns: Exit code.
    """
    if namespace is not None:
        return _check_namespace(settings, namespace, out, os.environ)
    config = load_catalog(settings)
    _print_config(config, out)
    print(f"Authentication: {auth_status(settings)}", file=out)
    return EXIT_PROBLEMS if config.has_errors else EXIT_OK
