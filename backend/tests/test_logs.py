"""Tests of the log lines (:mod:`app.logs`)."""

import logging

from app.logs import LineFormatter


def test_details_follow_the_message_before_a_traceback() -> None:
    """Ensure the attributes of an event are part of its first line."""
    record = logging.makeLogRecord(
        {
            "levelname": "WARNING",
            "msg": "Sync finished",
            "purveyor.space": "tools",
            "purveyor.problems": 2,
            "exc_text": "Traceback",
        }
    )

    line = LineFormatter("%(levelname)s %(message)s").format(record)

    assert line == (
        "WARNING Sync finished purveyor.space='tools' purveyor.problems=2"
        "\nTraceback"
    )
