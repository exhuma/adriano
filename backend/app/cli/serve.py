"""
The ``adriano serve`` command.

``adriano serve`` is the container command: when
``ADRIANO_MIGRATE_ON_START`` is true (the default), it runs the same
locked migration as :mod:`app.cli.migrate` first (exit code 2 if it
fails), then replaces this process with Uvicorn serving
``app.main:app`` on ``0.0.0.0:8000`` with ``ADRIANO_WORKERS`` workers
(and ``ADRIANO_FORWARDED_ALLOW_IPS`` as ``--forwarded-allow-ips`` when
set).

Public API: :data:`SERVE_HOST`, :data:`SERVE_PORT`, :func:`add_parser`,
:func:`uvicorn_argv`, :func:`serve`.
"""

import argparse
import os
import sys
from typing import TextIO

from app.cli.common import EXIT_OK
from app.cli.migrate import migrate
from app.config import Settings

#: Address and port ``adriano serve`` binds (the image's EXPOSE).
SERVE_HOST = "0.0.0.0"
SERVE_PORT = 8000


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``serve`` subcommand.

    :param commands: Subparsers action of the main parser.
    """
    commands.add_parser(
        "serve",
        help="migrate (unless ADRIANO_MIGRATE_ON_START=false), then run "
        "the web server",
    )


def _exec(argv: list[str]) -> None:
    """
    Replace the current process with *argv* (never returns).

    :param argv: Program and arguments; ``argv[0]`` is the executable.
    """
    os.execv(argv[0], argv)


def uvicorn_argv(settings: Settings) -> list[str]:
    """
    Build the Uvicorn command line of ``adriano serve``.

    Uvicorn runs with this interpreter, so it always comes from the
    same environment as the application.

    :param settings: Application settings.
    :returns: The argument vector, executable first.
    """
    argv = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        SERVE_HOST,
        "--port",
        str(SERVE_PORT),
        "--workers",
        str(settings.workers),
    ]
    if settings.forwarded_allow_ips:
        argv += ["--forwarded-allow-ips", settings.forwarded_allow_ips]
    return argv


def serve(settings: Settings, out: TextIO) -> int:
    """
    Run ``serve``: optionally migrate, then exec Uvicorn.

    :param settings: Application settings.
    :param out: Output stream.
    :returns: Exit code (only when the migration fails; otherwise the
        process is replaced).
    """
    if settings.migrate_on_start:
        code = migrate(settings, out)
        if code != EXIT_OK:
            return code
    out.flush()
    _exec(uvicorn_argv(settings))
    return EXIT_OK
