"""
The log of the application: one line for each event, on standard error.

The libraries for the sign-in and for spaces and sources say what
happened in the message and to what in extra attributes of the record,
so the attributes are written as well.
"""

import logging

#: What every record has; anything else was given by the caller.
_STANDARD = frozenset(
    vars(logging.makeLogRecord({})).keys() | {"message", "asctime", "taskName"}
)

#: Whose events are logged; of all others, only warnings are.
_OURS = ("app", "alembic", "purveyor", "turnstile")


class LineFormatter(logging.Formatter):
    """One line for each record, with its extra attributes at the end."""

    def format(self, record: logging.LogRecord) -> str:
        """
        Format a record.

        :param record: The record.
        :returns: The line; a traceback follows on lines of its own.
        """
        first, newline, rest = super().format(record).partition("\n")
        more = [
            f"{key}={value!r}"
            for key, value in vars(record).items()
            if key not in _STANDARD
        ]
        return " ".join([first, *more]) + newline + rest


def configure_logging() -> None:
    """Write the log, unless whoever runs this process has set one up."""
    handler = logging.StreamHandler()
    handler.setFormatter(
        LineFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logging.basicConfig(handlers=[handler])
    for name in _OURS:
        logging.getLogger(name).setLevel(logging.INFO)
