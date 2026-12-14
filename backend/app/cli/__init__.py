"""
The ``adriano`` command line (admin processes run as one-off commands).

Commands, one module each:

- ``adriano check-config [--namespace ID]`` --
  :mod:`app.cli.check_config`; needs no database.
- ``adriano poll --namespace ID [--source ID]`` -- :mod:`app.cli.poll`.
- ``adriano seed-synthetic ...`` -- :mod:`app.cli.seed_synthetic`.
- ``adriano migrate`` -- :mod:`app.cli.migrate`.
- ``adriano serve`` -- :mod:`app.cli.serve`.

Outbound TLS: ``check-config``, ``poll``, ``seed-synthetic`` and
``serve`` build the shared outbound TLS context (:mod:`app.tls`) before
doing anything else, so an unloadable ``ADRIANO_EXTRA_CA_CERTS`` entry
stops them with exit code 2 (``serve`` before migrating). ``migrate``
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

from app.cli import check_config, migrate, poll, seed_synthetic, serve
from app.cli.common import EXIT_OK, load_outbound_tls
from app.config import Settings, get_settings

#: Commands that can make outbound HTTPS calls (OIDC, network
#: sources); they load the outbound TLS context first.
OUTBOUND_COMMANDS = frozenset(
    {"check-config", "poll", "seed-synthetic", "serve"}
)


def _parser() -> argparse.ArgumentParser:
    """
    Build the argument parser.

    :returns: The parser.
    """
    parser = argparse.ArgumentParser(
        prog="adriano", description="adriano ADR catalog administration"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check_config.add_parser(commands)
    poll.add_parser(commands)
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
    args = _parser().parse_args(argv)
    settings = settings or get_settings()
    stream = out or sys.stdout
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    if args.command in OUTBOUND_COMMANDS:
        code = load_outbound_tls(settings)
        if code != EXIT_OK:
            return code
    if args.command == "check-config":
        return check_config.check_config(settings, stream, args.namespace)
    if args.command == "seed-synthetic":
        return seed_synthetic.seed_synthetic(settings, args, stream)
    if args.command == "migrate":
        return migrate.migrate(settings, stream)
    if args.command == "serve":
        return serve.serve(settings, stream)
    return poll.poll(settings, args.namespace, args.source, stream)


def run() -> None:
    """Console-script entry point (``adriano``)."""
    sys.exit(main())
