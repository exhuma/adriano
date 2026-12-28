"""
Value types of the sources of a space, crossing the storage port.

Sources, their jobs and their files belong to the ``purveyor`` library;
these types hold what the catalog shows of them. Import them through
:mod:`app.storage.port`, which re-exports them.
"""

import datetime
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from app.storage.values import JsonObject


class SyncStatus(StrEnum):
    """How the latest finished sync of a source ended."""

    NEVER = "never"
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"


class SyncActivity(StrEnum):
    """What happens to a source right now."""

    IDLE = "idle"
    QUEUED = "queued"
    RUNNING = "running"


@dataclass(frozen=True, slots=True, kw_only=True)
class SourceState:
    """
    A source and how its syncs are doing.

    :param id: Id of the source.
    :param space: Short name of its space.
    :param name: Name the managers gave it.
    :param adapter: Kind of source: ``git``, ``gitlab`` or ``folder``.
    :param settings: What it reads; no secrets.
    :param interval: Time between two syncs.
    :param activity: What happens right now.
    :param waiting_since: When the waiting sync was asked for, while no
        runner has taken it.
    :param last_attempt_at: End of the latest sync.
    :param last_success_at: End of the latest sync that did not fail.
    :param last_status: How the latest sync ended; ``partial`` means it
        read the source and reported problems.
    :param problems: What the latest sync reported: ``code``,
        ``subject`` and ``message`` each.
    """

    id: uuid.UUID
    space: str
    name: str
    adapter: str
    settings: JsonObject
    interval: datetime.timedelta
    activity: SyncActivity
    waiting_since: datetime.datetime | None
    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: SyncStatus
    problems: tuple[Mapping[str, str], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PushTarget:
    """
    The source a push token belongs to.

    :param id: Id of the source.
    :param space: Short name of its space.
    :param name: Name of the source.
    :param adapter: Kind of source.
    :param settings: What it reads; no secrets.
    :param projects: The projects its last sync found.
    """

    id: uuid.UUID
    space: str
    name: str
    adapter: str
    settings: JsonObject
    projects: frozenset[str]
