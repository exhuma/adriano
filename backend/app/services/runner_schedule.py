"""
When an ingest runner's next scheduled poll and prune are due.

Pacing only: :class:`RunnerSchedule` counts on the runner's monotonic
clock and answers "is it due?"; the runner
(:mod:`app.services.ingest_runner`) does the work and reports back. It
reads and writes nothing.

**Schedule.** The next scheduled poll is due the poll interval after
the last whole-namespace job finished
(:meth:`RunnerSchedule.namespace_polled`). The runner counts the
interval on its monotonic clock from that finish; the runner row's
``next_poll_at`` is the finish plus the interval, by the database
clock. An interval of ``0`` means on request only. A poll that was
reported due counts as requested: the next one waits for a finish.

**Pruning** of old jobs is due at the first step, then at most every
:data:`PRUNE_EVERY_SECONDS`.

Public API: :data:`PRUNE_EVERY_SECONDS`, :class:`RunnerSchedule`.
"""

import datetime

from app.clock import MonotonicClock

#: Seconds between two prunes of old jobs.
PRUNE_EVERY_SECONDS = 3600.0


class RunnerSchedule:
    """
    The pacing of one runner's scheduled polls and prunes.

    :param clock: Monotonic time source.
    :param poll_interval_minutes: Minutes between scheduled polls;
        ``0`` polls on request only.
    """

    def __init__(
        self, clock: MonotonicClock, poll_interval_minutes: int
    ) -> None:
        """
        Start with no poll scheduled and a prune due.

        :param clock: Monotonic time source.
        :param poll_interval_minutes: Minutes between scheduled polls.
        """
        self._clock = clock
        self._interval = datetime.timedelta(minutes=poll_interval_minutes)
        self._next_poll: float | None = None
        self._next_prune: float | None = None

    def poll_due(self) -> bool:
        """
        Tell whether a scheduled poll is due; it then counts as requested.

        :returns: Whether to request one now.
        """
        due = self._next_poll
        if due is None or self._clock() < due:
            return False
        self._next_poll = None
        return True

    def namespace_polled(
        self, finished_at: datetime.datetime | None
    ) -> datetime.datetime | None:
        """
        Count the interval from a whole-namespace job that just ended.

        :param finished_at: When it ended, by the database clock.
        :returns: When the next scheduled poll is due by the database
            clock; ``None`` when polls are on request only.
        """
        if not self._interval or finished_at is None:
            return None
        self._next_poll = self._clock() + self._interval.total_seconds()
        return finished_at + self._interval

    def prune_due(self) -> bool:
        """
        Tell whether old jobs are due for pruning.

        The next prune is then due :data:`PRUNE_EVERY_SECONDS` later.

        :returns: Whether to prune now.
        """
        now = self._clock()
        if self._next_prune is not None and now < self._next_prune:
            return False
        self._next_prune = now + PRUNE_EVERY_SECONDS
        return True
