"""
The ``adriano poll`` command.

``adriano poll --namespace ID [--source ID]`` syncs the namespace's
registrations into the database and polls every pollable registration
of the namespace (or one). Nothing outside the namespace is synced,
polled or cleared. Exit code 0 when every polled registration is
``ok``, 1 when any is ``partial``, ``failed`` or ``disabled``, 2 for
usage errors (a namespace that is not configured, a ``--source`` that
is not a registration of the namespace) or when the registrations
cannot be synced.

Scheduling is external (cron, Kubernetes CronJob); see
``docs/developer/decisions/0008-external-poll-job.rst``. This module
only phrases results; the work is done by :mod:`app.services`.

Public API: :func:`add_parser`, :func:`poll`.
"""

import argparse
import asyncio
import sys
from typing import TextIO

from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import CatalogConfig
from app.cli.common import (
    EXIT_OK,
    EXIT_PROBLEMS,
    EXIT_USAGE,
    print_database_error,
)
from app.composition import (
    build_polling_service,
    build_store_provider,
    load_catalog,
    log_problems,
)
from app.config import Settings
from app.domain.frontmatter import JsonValue
from app.errors import NotFoundError
from app.services.polling import PollOutcome
from app.services.registrations import sync_namespace
from app.storage.port import PollStatus


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``poll`` subcommand and its arguments.

    :param commands: Subparsers action of the main parser.
    """
    parser = commands.add_parser(
        "poll", help="poll one namespace's source registrations"
    )
    parser.add_argument(
        "--namespace", metavar="ID", required=True, help="the namespace"
    )
    parser.add_argument(
        "--source", metavar="ID", help="poll only this registration"
    )


def _print_outcome(outcome: PollOutcome, out: TextIO) -> None:
    """
    Print one poll outcome.

    :param outcome: The outcome.
    :param out: Output stream.
    """
    c = outcome.counts
    print(
        f"{outcome.source_id}: {outcome.status} (projects {c.projects}, "
        f"documents {c.documents}, fetched {c.fetched}, unchanged "
        f"{c.unchanged}, created {c.created}, updated {c.updated}, "
        f"deleted {c.deleted}, moved {c.moved}, failed {c.failed})",
        file=out,
    )
    for problem in outcome.problems:
        where = "/".join(p for p in (problem.project, problem.path) if p)
        suffix = f" [{where}]" if where else ""
        print(f"  {problem.code}{suffix}: {problem.message}", file=out)


async def _run_poll(
    settings: Settings,
    config: CatalogConfig,
    namespace: str,
    source_id: str | None,
) -> list[PollOutcome]:
    """
    Sync the namespace's registrations and poll them.

    :param settings: Application settings.
    :param config: Loaded configuration.
    :param namespace: A configured namespace.
    :param source_id: Only this registration, or all of the namespace.
    :returns: The outcomes.
    :raises NotFoundError: If *source_id* is not a registration of the
        namespace.
    """
    provider = build_store_provider(settings)
    config = sync_namespace(provider, config, namespace) or config
    service = build_polling_service(provider, config, namespace)
    trigger: JsonValue = {"trigger": "cli"}
    if source_id is not None:
        return [await service.poll_source(source_id, trigger=trigger)]
    return await service.poll_all(trigger=trigger)


def poll(
    settings: Settings, namespace: str, source_id: str | None, out: TextIO
) -> int:
    """
    Run ``poll``.

    :param settings: Application settings.
    :param namespace: The namespace to poll.
    :param source_id: Only this registration, or all of the namespace.
    :param out: Output stream.
    :returns: Exit code.
    """
    config = load_catalog(settings)
    log_problems(config)
    if config.get_namespace(namespace) is None:
        print(
            f"error: namespace {namespace!r} is not configured; "
            f"`adriano check-config` lists the namespaces",
            file=sys.stderr,
        )
        return EXIT_USAGE
    try:
        outcomes = asyncio.run(
            _run_poll(settings, config, namespace, source_id)
        )
    except NotFoundError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_USAGE
    except SQLAlchemyError as exc:
        print_database_error(exc)
        return EXIT_USAGE
    if not outcomes:
        print(
            "nothing to poll: no enabled registration with poll intake",
            file=out,
        )
    for outcome in outcomes:
        _print_outcome(outcome, out)
    if all(outcome.status is PollStatus.OK for outcome in outcomes):
        return EXIT_OK
    return EXIT_PROBLEMS
