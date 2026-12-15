"""
The monotonic time source of long-lived objects.

They take it as a parameter, so tests move time instead of sleeping.

Public API: :data:`MonotonicClock`, :data:`Clock`, :func:`utc_now`.
"""

import datetime
from collections.abc import Callable

#: Monotonic time in seconds (:func:`time.monotonic`), for intervals
#: only, never for dates.
type MonotonicClock = Callable[[], float]

#: Wall-clock time as an aware datetime, for dates.
type Clock = Callable[[], datetime.datetime]


def utc_now() -> datetime.datetime:
    """
    Read the current UTC time.

    :returns: An aware datetime.
    """
    return datetime.datetime.now(datetime.UTC)
