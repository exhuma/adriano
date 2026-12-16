"""
Exit codes and error phrasing shared by the ``adriano`` commands.

Public API: :data:`EXIT_OK`, :data:`EXIT_PROBLEMS`, :data:`EXIT_USAGE`,
:func:`load_outbound_tls`, :func:`print_database_error`,
:func:`resolve_namespace`.
"""

import sys

from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import CatalogConfig, ConfigFileStatus, NamespaceConfig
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


def resolve_namespace(
    config: CatalogConfig, namespace: str
) -> NamespaceConfig | None:
    """
    Find the namespace a command works on, or explain on stderr why not.

    The catalog file not loading and the namespace not being configured
    get different messages; each command picks its own exit code.

    :param config: Loaded configuration.
    :param namespace: The namespace id given on the command line.
    :returns: The namespace, or ``None`` once the error is printed.
    """
    if config.file_status is not ConfigFileStatus.OK:
        reasons = "; ".join(problem.message for problem in config.problems)
        print(
            f"error: the catalog file did not load "
            f"({config.file_status}): {reasons}",
            file=sys.stderr,
        )
        return None
    found = config.get_namespace(namespace)
    if found is None:
        listed = ", ".join(sorted(config.namespace_ids())) or "none"
        print(
            f"error: namespace {namespace!r} is not configured "
            f"(configured: {listed})",
            file=sys.stderr,
        )
    return found
