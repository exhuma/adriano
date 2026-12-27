"""Exit codes and error phrasing shared by the ``adriano`` commands."""

import sys

from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import CatalogConfig, ConfigFileStatus, SpaceConfig
from app.config import Settings
from app.errors import ConfigurationError
from app.tls import ssl_context_from_settings

EXIT_OK = 0
EXIT_PROBLEMS = 1
EXIT_USAGE = 2


def load_outbound_tls(settings: Settings) -> int:
    """
    Build the outbound TLS context, so a bad CA file fails early.

    :param settings: Application settings.
    :returns: Exit code: :data:`EXIT_OK`, or :data:`EXIT_USAGE` when
        an ``ADRIANO_EXTRA_CA_CERTS`` entry cannot be loaded.
    """
    try:
        ssl_context_from_settings(settings)
    except ConfigurationError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK


def print_database_error(exc: SQLAlchemyError) -> None:
    """
    Explain a database failure on stderr.

    :param exc: The error.
    """
    print(
        f"error: database unavailable or not migrated "
        f"({type(exc).__name__}); check ADRIANO_DATABASE_URL and run "
        f"`adriano migrate` (development: `task db:up && task migrate`)",
        file=sys.stderr,
    )


def resolve_space(config: CatalogConfig, space: str) -> SpaceConfig | None:
    """
    Find the space a command works on, or explain on stderr why not.

    The catalog file not loading and the space not being configured
    get different messages; each command picks its own exit code.

    :param config: Loaded configuration.
    :param space: The space id given on the command line.
    :returns: The space, or ``None`` once the error is printed.
    """
    if config.file_status is not ConfigFileStatus.OK:
        reasons = "; ".join(problem.message for problem in config.problems)
        print(
            f"error: the catalog file did not load "
            f"({config.file_status}): {reasons}",
            file=sys.stderr,
        )
        return None
    found = config.get_space(space)
    if found is None:
        listed = ", ".join(sorted(config.space_ids())) or "none"
        print(
            f"error: space {space!r} is not configured (configured: {listed})",
            file=sys.stderr,
        )
    return found
