"""
The monotonic time source of long-lived objects.

They take it as a parameter, so tests move time instead of sleeping.

Public API: :data:`MonotonicClock`.
"""

from collections.abc import Callable

#: Monotonic time in seconds (:func:`time.monotonic`), for intervals
#: only, never for dates.
type MonotonicClock = Callable[[], float]
