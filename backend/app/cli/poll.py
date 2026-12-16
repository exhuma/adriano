"""
The ``adriano poll`` command.

``adriano poll --namespace ID [--source ID]`` runs one poll of the
namespace now, on the ingest runner's code path
(:func:`app.services.ingest_jobs.poll_once`): it takes the namespace's
runner lease, syncs the namespace's registrations, requests a ``cli``
job and runs it. Nothing outside the namespace is synced, polled or
cleared. While an ``adriano runner`` holds the lease, ``poll`` refuses
and names the ways to ask the runner instead.

Exit code 0 when every polled registration is ``ok``; 1 when any is
``partial`` or ``failed``, when the registration cannot be polled,
when the job failed, or when the lease was lost while polling; 2 for
usage errors (a catalog file that did not load, a namespace that is not
configured, a ``--source`` that is not a registration of the
namespace), when a runner holds the namespace's lease, or when the
database cannot be used.

This module only phrases results; the work is done by
:mod:`app.services`.

Public API: :func:`add_parser`, :func:`poll`.
"""

import argparse
import sys
from dataclasses import replace
from typing import TextIO

from sqlalchemy.exc import SQLAlchemyError

from app.catalog_config import CatalogConfig
from app.cli.common import (
    EXIT_OK,
    EXIT_PROBLEMS,
    EXIT_USAGE,
    print_database_error,
    resolve_namespace,
)
from app.composition import build_store_provider, log_problems
from app.config import Settings
from app.errors import ConflictError, LeaseLostError, NotFoundError
from app.runner_composition import (
    job_context,
    load_runner_catalog,
    new_instance_id,
    open_lease,
)
from app.services.ingest_jobs import JobResult, poll_once
from app.services.ingest_runner import Lease
from app.services.polling import PollOutcome
from app.storage.port import PollStatus


def add_parser(commands: argparse._SubParsersAction) -> None:
    """
    Register the ``poll`` subcommand and its arguments.

    :param commands: Subparsers action of the main parser.
    """
    parser = commands.add_parser(
        "poll", help="poll one namespace's source registrations now"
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


def _print_lease_held(namespace: str) -> None:
    """
    Explain on stderr that a runner holds the namespace's lease.

    :param namespace: The namespace.
    """
    print(
        f"error: the ingest runner of namespace {namespace!r} is running "
        f"and holds its lease; ask it to poll instead: Poll now on the "
        f"Sources page, or POST /api/v1/ns/{namespace}/sources/jobs",
        file=sys.stderr,
    )


def _run(
    settings: Settings,
    config: CatalogConfig,
    namespace: str,
    lease: Lease,
    source_id: str | None,
) -> JobResult:
    """
    Sync the namespace and run one ``cli`` job; the lease is held.

    :param settings: Application settings.
    :param config: Loaded configuration (with adapter openers).
    :param namespace: A configured namespace.
    :param lease: Its lease, held; the job's writes check it.
    :param source_id: Only this registration, or all of the namespace.
    :returns: The finished job and its outcomes.
    :raises NotFoundError: If *source_id* is not a registration of the
        namespace.
    :raises ConflictError: If the registration cannot be polled.
    :raises LeaseLostError: If the lease was lost while polling.
    """
    provider = build_store_provider(settings)
    context = job_context(provider, config, namespace, new_instance_id())
    context = replace(context, check_lease=lease.check)
    return poll_once(context, source_id)


def _report(result: JobResult, source_id: str | None, out: TextIO) -> int:
    """
    Print a finished job and choose the exit code.

    :param result: The job and its outcomes.
    :param source_id: The registration asked for, if any.
    :param out: Output stream.
    :returns: Exit code.
    """
    job = result.job
    if job.error is not None:
        print(f"error: the poll failed: {job.error.message}", file=sys.stderr)
        return EXIT_PROBLEMS
    if source_id is not None and job.source_id is None:
        print(
            "a pending poll of the whole namespace covered the request",
            file=out,
        )
    if not result.outcomes:
        print(
            "nothing to poll: no enabled registration with poll intake",
            file=out,
        )
    for outcome in result.outcomes:
        _print_outcome(outcome, out)
    if all(outcome.status is PollStatus.OK for outcome in result.outcomes):
        return EXIT_OK
    return EXIT_PROBLEMS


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
    config = load_runner_catalog(settings, namespace)
    if resolve_namespace(config, namespace) is None:
        return EXIT_USAGE
    log_problems(config, namespace)
    try:
        with open_lease(settings, namespace) as lease:
            if not lease.try_acquire():
                _print_lease_held(namespace)
                return EXIT_USAGE
            result = _run(settings, config, namespace, lease, source_id)
    except NotFoundError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_USAGE
    except (ConflictError, LeaseLostError) as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return EXIT_PROBLEMS
    except SQLAlchemyError as exc:
        print_database_error(exc)
        return EXIT_USAGE
    return _report(result, source_id, out)
