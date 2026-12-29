"""
How runners reach Adriano, and the runner that comes with it.

Runners are programs of the ``purveyor`` library. They ask Adriano for work
over HTTP (:data:`~app.errors.RUNNER_PREFIX`), read the source and deliver
its files. Adriano then brings its records in line with them
(:mod:`app.services.sync`), in the transaction that makes the files the
present ones.
"""

import contextlib
import functools
import logging
import tempfile
import tomllib
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path

from purveyor.builtin import BuiltInRunner
from purveyor.cipher import Cipher
from purveyor.sources.models import Source
from purveyor.spaces.models import Space
from purveyor.sync import content
from purveyor.sync.content import StoredFile
from purveyor.sync.delivery import Problem
from purveyor.web import RunnerApi
from purveyor.worker.config import SERVER_ENV, ConfigError, load
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.errors import RUNNER_PREFIX, ConfigurationError
from app.services.ingest import IncomingDocument
from app.services.sync import change_token, sync_source
from app.storage.postgres.store import PostgresCatalogStore

__all__ = [
    "ADR_FILES",
    "built_in_runner",
    "check_built_in_runner",
    "runner_api",
    "runner_configuration",
]

logger = logging.getLogger(__name__)

#: Only files named ``YYYY-MM-DD-<title>.md`` can be ADRs.
ADR_FILES = "**/" + "-".join(["[0-9]" * 4, "[0-9]" * 2, "[0-9]" * 2]) + "-*.md"

#: The ref of a record whose source names none: the default branch of a
#: repository, or a folder.
DEFAULT_REF = "HEAD"


def _read(file: StoredFile) -> bytes:
    """
    Open one file of a source and read it.

    :param file: A file from the listing of the source.
    :returns: Its content.
    :raises purveyor.errors.NotFoundError: If a sync has removed the
        content since the listing.
    """
    with file.open() as stream:
        return stream.read()


def _documents(
    session: Session, source_id: uuid.UUID, space: str
) -> Iterator[IncomingDocument]:
    """
    List the present files of a source, without opening them.

    :param session: The session of the sync.
    :param source_id: Id of the source.
    :param space: Short name of its space.
    :returns: The documents by project and path.
    """
    source = session.get_one(Source, source_id)
    ref = source.settings.get("ref") or DEFAULT_REF
    for file in content.files(session, source_id):
        yield IncomingDocument(
            source_id=source_id,
            space=space,
            project=file.collection,
            path=file.path,
            ref=ref,
            read=functools.partial(_read, file),
            change_token=change_token(file.sha256, file.url, file.author, ref),
            source_url=file.url or None,
            author=file.author or None,
        )


def on_synced(session: Session, source: Source) -> Iterable[Problem]:
    """
    Take over the files a runner delivered.

    :param session: The session of the library, which ends the
        transaction.
    :param source: The source that was read.
    :returns: What the managers of the space should know.
    """
    space = session.get_one(Space, source.space_id).slug
    problems = sync_source(
        PostgresCatalogStore(session),
        source.id,
        space,
        lambda source_id: _documents(session, source_id, space),
    )
    return [
        Problem(code=p.code, message=p.message, subject=p.subject)
        for p in problems
    ]


def runner_api(sessions: sessionmaker[Session], cipher: Cipher) -> RunnerApi:
    """
    Describe Adriano to the interface for runners.

    :param sessions: Opens the database.
    :param cipher: Decrypts the access tokens of sources.
    :returns: The description for ``runner_router``.
    """
    return RunnerApi(
        sessions=sessions,
        cipher=cipher,
        include=(ADR_FILES,),
        on_synced=on_synced,
    )


def _certificates(paths: Iterable[Path]) -> str:
    """
    Join certificate files into one.

    :param paths: PEM files, or folders with ``.pem`` and ``.crt`` files.
    :returns: Their content.
    """
    files = [
        file
        for path in paths
        for file in (sorted(path.iterdir()) if path.is_dir() else [path])
        if file == path or file.suffix in {".pem", ".crt"}
    ]
    return "\n".join(file.read_text(encoding="utf-8") for file in files)


@contextlib.contextmanager
def runner_configuration(settings: Settings) -> Iterator[Path | None]:
    """
    Give the built-in runner its configuration file.

    The runner takes one file with own certificates, named in its
    configuration. So ``ADRIANO_EXTRA_CA_CERTS`` reaches it through a
    copy of the configuration that names them, unless the operator's
    configuration names certificates itself.

    :param settings: Application settings.
    :returns: A context manager yielding the file, if there is one.
    """
    given = settings.runner_config
    text = given.read_text(encoding="utf-8") if given else ""
    if not settings.extra_ca_certs or "ca_file" in tomllib.loads(text):
        yield given
        return
    with tempfile.TemporaryDirectory(prefix="adriano-runner-") as folder:
        bundle = Path(folder, "ca.pem")
        bundle.write_text(
            _certificates(settings.extra_ca_certs), encoding="utf-8"
        )
        config = Path(folder, "runner.toml")
        config.write_text(f'ca_file = "{bundle}"\n{text}', encoding="utf-8")
        yield config


def _server(settings: Settings) -> str:
    """
    Name the address at which the built-in runner asks for work.

    :param settings: Application settings.
    :returns: The address, on the machine itself.
    """
    return f"http://127.0.0.1:{settings.serve_port}{RUNNER_PREFIX}"


def check_built_in_runner(settings: Settings) -> None:
    """
    Check the configuration of the built-in runner, if it is switched on.

    :param settings: Application settings.
    :raises ConfigurationError: If its configuration file is wrong.
    """
    if not settings.built_in_runner:
        return
    try:
        with runner_configuration(settings) as config:
            load(config, {SERVER_ENV: _server(settings)})
    except (ConfigError, OSError, ValueError) as exc:
        raise ConfigurationError(f"ADRIANO_RUNNER_CONFIG: {exc}") from exc


@contextlib.contextmanager
def built_in_runner(
    settings: Settings, sessions: sessionmaker[Session], cipher: Cipher
) -> Iterator[None]:
    """
    Keep the built-in runner going while the application runs.

    :param settings: Application settings.
    :param sessions: Opens the database.
    :param cipher: Gives the runner its token.
    :returns: A context manager around the life of the application.
    :raises ConfigurationError: If its configuration file is wrong.
    """
    if not settings.built_in_runner:
        yield
        return
    check_built_in_runner(settings)
    with (
        runner_configuration(settings) as config,
        BuiltInRunner(sessions, cipher, _server(settings), config=config),
    ):
        logger.info("built-in runner started")
        yield
