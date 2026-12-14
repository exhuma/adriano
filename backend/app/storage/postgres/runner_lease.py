"""
The leader lease of a namespace's ingest runner.

At most one process runs a namespace's poll jobs: the one holding the
namespace's lease, a session-level advisory lock
(``pg_try_advisory_lock``) on a dedicated connection, in the style of
the migration lock (:mod:`app.storage.postgres.migrations`): a
``NullPool`` engine in ``AUTOCOMMIT`` mode, so the lock lives exactly
as long as that database session and PostgreSQL releases it when the
process dies or the connection drops. The same connection listens on
:data:`~app.storage.postgres.poll_jobs.POLL_JOB_CHANNEL`.

The lock key is single-key (``bigint``): the first eight bytes of the
SHA-256 of ``adriano-runner``, a NUL byte and the namespace id, read as
a signed big-endian integer (:func:`lease_key`). A hash this wide
makes a collision between two namespaces, which would keep one runner a
standby forever, practically impossible; single-key locks never
conflict with the two-key locks of the store
(:mod:`app.storage.postgres.store`).

Runners need a direct or session-mode connection: a PgBouncer in
transaction mode hands the session to other clients between statements,
which breaks both the session lock and ``LISTEN``.

Notifications that arrive while the runner is busy are kept by the
driver until the next :meth:`RunnerLease.wait`, which returns as soon
as one carries the lease's namespace and ignores the others.

Public API: :data:`SLICE_SECONDS`, :func:`lease_key`,
:class:`RunnerLease`.
"""

import hashlib
import logging
import time
from types import TracebackType
from typing import Self, cast

import psycopg
from sqlalchemy import Connection, Engine, create_engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.database import _make_engine_url
from app.errors import LeaseLostError
from app.storage.postgres.poll_jobs import POLL_JOB_CHANNEL

logger = logging.getLogger(__name__)

#: Longest single wait on the connection inside :meth:`RunnerLease.wait`.
SLICE_SECONDS = 1.0

_KEY_PREFIX = b"adriano-runner\0"


def lease_key(namespace: str) -> int:
    """
    Compute the advisory lock key of a namespace's lease.

    :param namespace: Namespace id.
    :returns: A signed 64-bit key.
    """
    digest = hashlib.sha256(_KEY_PREFIX + namespace.encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


class RunnerLease:
    """
    The lease of one namespace on a connection of its own.

    Use it as a context manager: entering opens the connection, leaving
    releases the lease and closes it.

    :param database_url: Plain ``postgresql://`` DSN.
    :param namespace: The namespace.
    """

    def __init__(self, database_url: str, namespace: str) -> None:
        """
        Prepare the lease; nothing is opened before ``__enter__``.

        :param database_url: Plain ``postgresql://`` DSN.
        :param namespace: The namespace.
        """
        self.namespace = namespace
        self.key = lease_key(namespace)
        self._url = database_url
        self._engine: Engine | None = None
        self._connection: Connection | None = None
        self._held = False

    def __enter__(self) -> Self:
        """
        Open the lease connection.

        :returns: The lease.
        :raises sqlalchemy.exc.SQLAlchemyError: If the database is
            unreachable.
        """
        engine = create_engine(
            _make_engine_url(self._url),
            poolclass=NullPool,
            isolation_level="AUTOCOMMIT",
        )
        try:
            self._connection = engine.connect()
        except BaseException:
            engine.dispose()
            raise
        self._engine = engine
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """
        Release the lease and close the connection, also a lost one.

        :param exc_type: Exception type, if the block raised.
        :param exc: The exception, if any.
        :param traceback: Its traceback, if any.
        """
        self.release()
        if self._connection is not None:
            try:
                self._connection.close()
            except SQLAlchemyError as exc:
                logger.debug("lease connection closed: %s", exc)
            self._connection = None
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _open(self) -> Connection:
        """
        Return the lease connection.

        :returns: The connection.
        :raises RuntimeError: Outside the ``with`` block.
        """
        if self._connection is None:
            raise RuntimeError("the runner lease is not open")
        return self._connection

    def try_acquire(self) -> bool:
        """
        Take the lease if no other session holds it.

        :returns: Whether this process holds it.
        :raises sqlalchemy.exc.SQLAlchemyError: On a database error.
        """
        if not self._held:
            acquired = self._open().execute(
                select(func.pg_try_advisory_lock(self.key))
            )
            self._held = acquired.scalar_one() is True
        return self._held

    def listen(self) -> None:
        """
        Listen for new poll jobs on this connection.

        :raises LeaseLostError: If the connection is lost.
        """
        try:
            self._open().execute(text(f"LISTEN {POLL_JOB_CHANNEL}"))
        except SQLAlchemyError as exc:
            raise self._lost(exc) from exc

    def wait(self, seconds: float) -> bool:
        """
        Wait for a NOTIFY carrying this lease's namespace.

        Waits in slices of at most :data:`SLICE_SECONDS`; notifications
        of other namespaces are consumed and ignored. ``0`` only looks
        at what has arrived.

        :param seconds: Longest wait.
        :returns: Whether one arrived.
        :raises LeaseLostError: If the connection is lost.
        """
        deadline = time.monotonic() + seconds
        while True:
            pause = min(SLICE_SECONDS, max(0.0, deadline - time.monotonic()))
            if self._receive(pause):
                return True
            if time.monotonic() >= deadline:
                return False

    def _receive(self, timeout: float) -> bool:
        """
        Read the notifications that arrive within *timeout*.

        :param timeout: Seconds; returns early after a notification.
        :returns: Whether one carried this lease's namespace.
        :raises LeaseLostError: If the connection is lost.
        """
        driver = cast(
            psycopg.Connection, self._open().connection.driver_connection
        )
        try:
            payloads = [
                notify.payload
                for notify in driver.notifies(timeout=timeout, stop_after=1)
            ]
        except psycopg.Error as exc:
            raise self._lost(exc) from exc
        return self.namespace in payloads

    def check(self) -> None:
        """
        Make sure the lease connection, and so the lock, is alive.

        :raises LeaseLostError: If the lease is not held or the
            connection is lost.
        """
        if not self._held:
            raise LeaseLostError(
                f"the runner lease of namespace {self.namespace!r} is not held"
            )
        try:
            self._open().execute(select(1))
        except SQLAlchemyError as exc:
            raise self._lost(exc) from exc

    def release(self) -> None:
        """
        Release the lease and stop listening; best effort.

        Closing the connection releases both anyway.
        """
        if self._connection is None or not self._held:
            return
        self._held = False
        try:
            self._connection.execute(select(func.pg_advisory_unlock(self.key)))
            self._connection.execute(text("UNLISTEN *"))
        except SQLAlchemyError as exc:
            logger.warning("lease not released: %s", type(exc).__name__)

    def _lost(self, exc: Exception) -> LeaseLostError:
        """
        Describe a lost lease connection.

        :param exc: The database error.
        :returns: The error to raise.
        """
        self._held = False
        return LeaseLostError(
            f"lost the runner lease of namespace {self.namespace!r}: "
            f"{type(exc).__name__}"
        )
