"""
Golden-file helper of the HTTP golden tests.

:func:`check` compares a response body, with volatile values replaced,
to ``data/<name>.json``. Set ``GOLDEN_UPDATE=1`` to (re)write the files
from the current behaviour; review the diff before committing.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"
_TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
#: UUIDs the tests fix themselves (access-test constants, ``F0...``).
_FIXED = re.compile(r"^(a0a0a0a0|b0b0b0b0|c0c0c0c0|d0d0d0d0|f0f0f0f0)-")
_UUID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)


def scrub(value: Any, volatile: dict[str, str], stable: frozenset[str]) -> Any:
    """
    Replace timestamps, random UUIDs and temp paths by placeholders.

    :param value: Decoded JSON.
    :param volatile: Mapping of random UUID to placeholder, filled in
        first-appearance order.
    :param stable: UUIDs fixed by the tests, kept verbatim.
    :returns: The scrubbed value.
    """
    if isinstance(value, dict):
        return {k: scrub(v, volatile, stable) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, volatile, stable) for v in value]
    if isinstance(value, str):
        if _TIMESTAMP.match(value):
            return "<timestamp>"

        def swap(match: re.Match[str]) -> str:
            found = match.group(0)
            if found in stable or _FIXED.match(found):
                return found
            return volatile.setdefault(found, f"<uuid-{len(volatile) + 1}>")

        value = _UUID.sub(swap, value)
        return re.sub(r"/[^\s\"']*/root", "<root>", value)
    return value


def check(
    name: str,
    body: Any,
    stable: frozenset[str] = frozenset(),
) -> None:
    """
    Assert that *body* equals the golden file *name*.

    :param name: File stem under ``data/``.
    :param body: Decoded JSON of the response.
    :param stable: UUIDs to keep verbatim.
    """
    actual = scrub(body, {}, stable)
    path = DATA / f"{name}.json"
    if os.environ.get("GOLDEN_UPDATE") == "1":
        path.write_text(
            json.dumps(actual, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n",
            encoding="utf-8",
        )
    expected = json.loads(path.read_text(encoding="utf-8"))
    assert actual == expected
