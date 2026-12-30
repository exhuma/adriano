"""
The ``adriano serve`` command.

``adriano serve`` is the container command. It first checks that the
sign-in and the built-in runner are configured (exit code 2 if not). When
``ADRIANO_MIGRATE_ON_START`` is true (the default), it runs the same
locked migration as :mod:`app.cli.migrate` (exit code 2 if it
fails), then replaces this process with Uvicorn serving
``app.main:app`` on port ``ADRIANO_SERVE_PORT`` with ``ADRIANO_WORKERS``
workers (and ``ADRIANO_FORWARDED_ALLOW_IPS`` as
``--forwarded-allow-ips`` when set).
"""

import argparse
import os
import sys
from typing import TextIO

from app.auth.sign_in import build_sign_in
from app.cli.common import EXIT_OK, EXIT_USAGE
from app.cli.migrate import migrate
from app.config import Settings
from app.errors import ConfigurationError
from app.spaces.runners import check_built_in_runner

#: How long a stop waits for open requests. A runner without work keeps a
#: request open much longer, and containers are killed after ten seconds.
_LAST_REQUESTS_SECONDS = 4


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
        "0.0.0.0",
        "--port",
        str(settings.serve_port),
        "--workers",
        str(settings.workers),
        "--timeout-graceful-shutdown",
        str(_LAST_REQUESTS_SECONDS),
    ]
    if settings.forwarded_allow_ips:
        argv += ["--forwarded-allow-ips", settings.forwarded_allow_ips]
    return argv


def serve(settings: Settings, out: TextIO) -> int:
    """
    Run ``serve``: check, optionally migrate, then exec Uvicorn.

    The settings are checked here because Uvicorn would restart workers
    that refuse to start again and again.

    :param settings: Application settings.
    :param out: Output stream.
    :returns: Exit code (only when a setting is wrong or the
        migration fails; otherwise the process is replaced).
    """
    try:
        build_sign_in(settings)
        check_built_in_runner(settings)
    except ConfigurationError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_USAGE
    if not settings.oidc_sign_in_roles:
        print(
            "warning: everybody with an account at the identity provider can "
            "sign in; ADRIANO_OIDC_SIGN_IN_ROLES limits this",
            file=sys.stderr,
        )
    if settings.migrate_on_start:
        code = migrate(settings, out)
        if code != EXIT_OK:
            return code
    out.flush()
    _exec(uvicorn_argv(settings))
    return EXIT_OK
