"""
The ``adriano`` command line (admin processes run as one-off commands).

Commands, one module each:

- ``adriano check-config [--namespace ID]`` --
  :mod:`app.cli.check_config`; needs no database.
- ``adriano poll --namespace ID [--source ID]`` -- :mod:`app.cli.poll`.
- ``adriano runner --namespace ID`` -- :mod:`app.cli.runner`.
- ``adriano seed-synthetic ...`` -- :mod:`app.cli.seed_synthetic`.
- ``adriano migrate`` -- :mod:`app.cli.migrate`.
- ``adriano serve`` -- :mod:`app.cli.serve`.

There is no default command: ``adriano`` alone prints the help to
stderr and exits with code 2.

Outbound TLS: ``check-config``, ``poll``, ``runner``,
``seed-synthetic`` and ``serve`` build the shared outbound TLS context
(:mod:`app.tls`) before doing anything else, so an unloadable
``ADRIANO_EXTRA_CA_CERTS`` entry stops them with exit code 2 (``serve``
before migrating). ``migrate``
makes no outbound HTTPS calls and does not load it: a broken CA mount
must not block the schema migration (the server container still
refuses to start). Every command logs to stderr at INFO, which
includes the list of extra CA certificates.

This package only parses arguments, dispatches and phrases results;
the work is done by :mod:`app.services`. Exit codes live in
:mod:`app.cli.common`.

Public API: :func:`main`, :func:`run`.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from typing import TextIO

from app.cli import (
    check_config,
    migrate,
    poll,
    runner,
    seed_synthetic,
    serve,
)
from app.cli.common import EXIT_OK, EXIT_USAGE, load_outbound_tls
from app.config import Settings, get_settings

#: Commands that can make outbound HTTPS calls (OIDC, network
#: sources); they load the outbound TLS context first.
OUTBOUND_COMMANDS = frozenset(
    {"check-config", "poll", "runner", "seed-synthetic", "serve"}
)


def _parser() -> argparse.ArgumentParser:
    """
    Build the argument parser.

    :returns: The parser.
    """
    parser = argparse.ArgumentParser(
        prog="adriano", description="adriano ADR catalog administration"
    )
    commands = parser.add_subparsers(dest="command")
    check_config.add_parser(commands)
    poll.add_parser(commands)
    runner.add_parser(commands)
    seed_synthetic.add_parser(commands)
    migrate.add_parser(commands)
    serve.add_parser(commands)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    out: TextIO | None = None,
) -> int:
    """
    Run the CLI.

    :param argv: Arguments without the program name (default: argv).
    :param settings: Settings override (default: from the environment).
    :param out: Output stream (default: stdout).
    :returns: Exit code.
    """
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    settings = settings or get_settings()
    stream = out or sys.stdout
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    if args.command in OUTBOUND_COMMANDS:
        code = load_outbound_tls(settings)
        if code != EXIT_OK:
            return code
    return _dispatch(args, settings, stream)


def _dispatch(args: argparse.Namespace, settings: Settings, out: TextIO) -> int:
    """
    Run the parsed command.

    :param args: Parsed arguments; ``command`` names a subcommand.
    :param settings: Application settings.
    :param out: Output stream.
    :returns: Exit code.
    :raises ValueError: If ``command`` names no known subcommand.
    """
    match args.command:
        case "check-config":
            return check_config.check_config(settings, out, args.namespace)
        case "poll":
            return poll.poll(settings, args.namespace, args.source, out)
        case "runner":
            return runner.runner(settings, args.namespace)
        case "seed-synthetic":
            return seed_synthetic.seed_synthetic(settings, args, out)
        case "migrate":
            return migrate.migrate(settings, out)
        case "serve":
            return serve.serve(settings, out)
    raise ValueError(f"unknown command {args.command!r}")


def run() -> None:
    """Console-script entry point (``adriano``)."""
    sys.exit(main())
