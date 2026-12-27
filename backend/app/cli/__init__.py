"""
The ``adriano`` command line (admin processes run as one-off commands).

Commands, one module each:

- ``adriano migrate`` -- :mod:`app.cli.migrate`.
- ``adriano serve`` -- :mod:`app.cli.serve`.

There is no default command: ``adriano`` alone prints the help to
stderr and exits with code 2.

Every command logs to stderr at INFO.

This package only parses arguments, dispatches and phrases results;
the work is done by :mod:`app.services`. Exit codes live in
:mod:`app.cli.common`.
"""

import argparse
import logging
import sys
from collections.abc import Sequence
from typing import TextIO

from app.cli import migrate, serve
from app.cli.common import EXIT_USAGE
from app.config import Settings, get_settings


def _parser() -> argparse.ArgumentParser:
    """
    Build the argument parser.

    :returns: The parser.
    """
    parser = argparse.ArgumentParser(
        prog="adriano", description="adriano ADR catalog administration"
    )
    commands = parser.add_subparsers(dest="command")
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
        case "migrate":
            return migrate.migrate(settings, out)
        case "serve":
            return serve.serve(settings, out)
    raise ValueError(f"unknown command {args.command!r}")


def run() -> None:
    """Console-script entry point (``adriano``)."""
    sys.exit(main())
