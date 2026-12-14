"""
Tests for the pacing of a runner's scheduled polls and prunes.

Pure: a fake monotonic clock, no database. The runner tests
(:mod:`tests.services.runner.test_runner_steps`) cover the same rules
through the runner.
"""

import datetime

from app.services.runner_schedule import PRUNE_EVERY_SECONDS, RunnerSchedule
from tests.services.runner.support import FakeClock

FINISHED = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC)


def test_poll_is_due_an_interval_after_the_namespace_poll() -> None:
    """Ensure the interval counts from the finish, and a due poll is taken."""
    clock = FakeClock()
    schedule = RunnerSchedule(clock, 15)
    before_any_poll = schedule.poll_due()

    next_poll_at = schedule.namespace_polled(FINISHED)
    clock.advance(15 * 60 - 1)
    early = schedule.poll_due()
    clock.advance(1)
    due, again = schedule.poll_due(), schedule.poll_due()

    assert next_poll_at == FINISHED + datetime.timedelta(minutes=15)
    assert (before_any_poll, early, due, again) == (False, False, True, False)


def test_zero_interval_schedules_nothing() -> None:
    """Ensure an interval of 0 never makes a poll due."""
    clock = FakeClock()
    schedule = RunnerSchedule(clock, 0)

    next_poll_at = schedule.namespace_polled(FINISHED)
    clock.advance(24 * 3600)

    assert (next_poll_at, schedule.poll_due()) == (None, False)


def test_prune_is_due_at_once_then_at_most_every_interval() -> None:
    """Ensure the first prune is due at once, the next one an hour on."""
    clock = FakeClock()
    schedule = RunnerSchedule(clock, 15)

    first = schedule.prune_due()
    clock.advance(PRUNE_EVERY_SECONDS - 1)
    early = schedule.prune_due()
    clock.advance(1)
    due = schedule.prune_due()

    assert (first, early, due) == (True, False, True)
