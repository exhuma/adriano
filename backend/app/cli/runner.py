"""
The ``adriano runner`` command.

``adriano runner --namespace ID`` runs the namespace's ingest runner
(:mod:`app.services.ingest_runner`): it polls the namespace on its
schedule (``ADRIANO_POLL_INTERVAL_MINUTES``) and whenever a poll job is
requested, until it receives SIGTERM or SIGINT. Then it lets the
current job finish, records that it stopped and exits.

Exit codes: 0 after SIGTERM or SIGINT; 1 when the runner loses its
lease connection or the database; 2 when the catalog file did not load
or the namespace is not configured (a namespace removed from the file
keeps its rows, hidden, and has no runner).

The runner needs a direct or session-mode database connection
(:mod:`app.storage.postgres.runner_lease`).

Public API: :func:`add_parser`, :func:`runner`.
"""

import argparse
import signal
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.cli.common import (
    EXIT_OK,
    EXIT_PROBLEMS,
    EXIT_USAGE,
    print_database_error,
    resolve_namespace,
)
from app.composition import log_problems
from app.config import Settings
from app.errors import LeaseLostError
from app.runner_composition import build_runner, load_runner_catalog, open_lease
from app.services.runner_heartbeat import LIVENESS_PATH

#: Signals that stop the runner after its current job.
STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``runner`` subcommand and its arguments.

    :param commands: Subparsers action of the main parser.
    """
    parser = commands.add_parser(
        "runner", help="run one namespace's ingest runner until stopped"
    )
    parser.add_argument(
        "--namespace", metavar="ID", required=True, help="the namespace"
    )


@contextmanager
def _stopping_on_signals(stop: threading.Event) -> Iterator[None]:
    """
    Set *stop* on SIGTERM and SIGINT while the block runs.

    :param stop: The runner's stop event.
    :returns: A context manager restoring the previous handlers.
    """
    previous = {
        number: signal.signal(number, lambda *_: stop.set())
        for number in STOP_SIGNALS
    }
    try:
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


def runner(
    settings: Settings, namespace: str, liveness_path: Path = LIVENESS_PATH
) -> int:
    """
    Run ``runner``.

    :param settings: Application settings.
    :param namespace: The namespace to run.
    :param liveness_path: The file the heartbeat touches, which the
        liveness probe checks.
    :returns: Exit code.
    """
    config = load_runner_catalog(settings, namespace)
    if resolve_namespace(config, namespace) is None:
        return EXIT_USAGE
    log_problems(config, namespace)
    stop = threading.Event()
    try:
        with (
            _stopping_on_signals(stop),
            open_lease(settings, namespace) as lease,
        ):
            ingest = build_runner(
                settings, config, namespace, lease, liveness_path
            )
            ingest.run(stop)
    except LeaseLostError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_PROBLEMS
    except SQLAlchemyError as exc:
        print_database_error(exc)
        return EXIT_PROBLEMS
    return EXIT_OK
