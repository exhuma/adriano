"""
The ``adriano migrate`` command.

``adriano migrate`` applies the database migrations (``alembic upgrade
head``) under a PostgreSQL advisory lock, so concurrent runs (replicas,
init containers) are safe. Exit code 0 on success, 2 when the database
is unreachable or a migration fails.

``migrate`` makes no outbound HTTPS calls and does not load the
outbound TLS context: a broken CA mount must not block the schema
migration (the server container still refuses to start).

Public API: :func:`add_parser`, :func:`migrate`.
"""

import argparse
import sys
from typing import TextIO

from sqlalchemy.exc import SQLAlchemyError

from app.cli.common import EXIT_OK, EXIT_USAGE
from app.config import Settings
from app.errors import ConfigurationError
from app.storage.postgres.migrations import upgrade_to_head


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``migrate`` subcommand.

    :param commands: Subparsers action of the main parser.
    """
    commands.add_parser(
        "migrate", help="apply the database migrations (advisory-locked)"
    )


def migrate(settings: Settings, out: TextIO) -> int:
    """
    Run ``migrate``.

    :param settings: Application settings.
    :param out: Output stream.
    :returns: Exit code.
    """
    try:
        upgrade_to_head(str(settings.database_url))
    except SQLAlchemyError as exc:
        print(
            f"error: migration failed ({type(exc).__name__}: {exc}); "
            "check ADRIANO_DATABASE_URL and that the database is "
            "reachable",
            file=sys.stderr,
        )
        return EXIT_USAGE
    except ConfigurationError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_USAGE
    print("database migrated to head", file=out)
    return EXIT_OK
