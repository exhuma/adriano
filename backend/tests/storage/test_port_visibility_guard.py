"""
Guard: every read of the storage port takes the caller's visibility.

The storage port is the one access choke point of the catalog (ADR
0027): a read that does not filter by the caller's
:class:`~app.domain.visibility.Visibility` would leak hidden namespaces.
This module walks every public method of
:class:`~app.storage.port.CatalogStore` and the protocols it is composed
of, and requires each one to be either

- a write or lock on :data:`WRITES`,
- an exempt read on :data:`EXEMPT_READS`, with the reason, or
- a method with a keyword-only ``visibility: Visibility`` parameter
  without a default, so no caller can leave it out.

A new read method without ``visibility`` fails
:func:`test_port_method_is_guarded` until it takes one or is exempted
here with a reason. The PostgreSQL store must implement every port
method with the same signature, so it cannot drop or default the
argument either.
"""

import inspect
from collections.abc import Callable, Mapping
from typing import Protocol

import pytest

from app.domain.visibility import Visibility
from app.storage.port import CatalogStore
from app.storage.postgres.store import PostgresCatalogStore

#: Methods that write or lock and return no rows the caller did not
#: hand in (results are identities, counts or the written row).
WRITES = frozenset(
    {
        "append_decision",
        "claim_next_poll_job",
        "claim_poll_job",
        "clear_pushed_at",
        "create_candidate",
        "delete_not_indexed",
        "delete_published",
        "enqueue_poll_job",
        "fail_running_poll_jobs",
        "finish_intake_run",
        "finish_poll_job",
        "heartbeat_runner",
        "hold_poll_job",
        "lock_published",
        "prune_poll_jobs",
        "put_not_indexed",
        "put_revision",
        "set_change_token",
        "set_next_poll",
        "start_intake_run",
        "stop_runner",
        "sync_registrations",
        "update_poll_status",
        "upsert_candidate",
        "upsert_published",
        "upsert_runner",
    }
)

#: Reads that are not filtered by visibility, each with the reason.
EXEMPT_READS: Mapping[str, str] = {
    "get_revision": "content-addressed: callers pass only digests taken "
    "from rows they can see",
    "list_change_tokens": "write side: the poll of one registration "
    "reads its own rows to detect changes",
    "find_intake_run": "write side: push intake of one registration "
    "looks up its own earlier delivery",
    "registration_namespaces": "returns namespace ids only, for the "
    "registration ids the sync's own configuration lists",
}


def port_methods(protocol: type) -> dict[str, Callable[..., object]]:
    """
    Collect the public methods of a protocol and its parent protocols.

    :param protocol: The protocol class.
    :returns: Method by name.
    """
    methods: dict[str, Callable[..., object]] = {}
    for cls in protocol.__mro__:
        if cls.__module__ in ("builtins", "typing"):
            continue
        for name, member in vars(cls).items():
            if not name.startswith("_") and inspect.isfunction(member):
                methods.setdefault(name, member)
    return methods


def guard_problem(name: str, method: Callable[..., object]) -> str | None:
    """
    Check one port method against the rule of this module.

    :param name: Method name.
    :param method: The method.
    :returns: Why it breaks the rule, or ``None``.
    """
    if name in WRITES or name in EXEMPT_READS:
        return None
    parameter = inspect.signature(method).parameters.get("visibility")
    if parameter is None:
        return f"{name} reads without a visibility argument"
    if parameter.kind is not inspect.Parameter.KEYWORD_ONLY:
        return f"{name}: visibility is not keyword-only"
    if parameter.default is not inspect.Parameter.empty:
        return f"{name}: visibility has a default"
    if parameter.annotation is not Visibility:
        return f"{name}: visibility is not a Visibility"
    return None


PORT = port_methods(CatalogStore)


@pytest.mark.parametrize("name", sorted(PORT))
def test_port_method_is_guarded(name: str) -> None:
    """Ensure each port method is a write, exempt or takes visibility."""
    problem = guard_problem(name, PORT[name])

    assert problem is None, problem


def test_classification_names_only_port_methods() -> None:
    """Ensure no stale entry exempts or allows a method that is gone."""
    listed = WRITES | EXEMPT_READS.keys()

    assert listed <= PORT.keys(), sorted(listed - PORT.keys())
    assert not WRITES & EXEMPT_READS.keys()


@pytest.mark.parametrize("name", sorted(PORT))
def test_postgres_store_has_the_port_signature(name: str) -> None:
    """Ensure the PostgreSQL store implements the port method as declared."""
    implementation = getattr(PostgresCatalogStore, name)

    assert inspect.signature(implementation) == inspect.signature(PORT[name])


_NOTHING = Visibility()


class _LeakyStore(Protocol):
    """A port with one unguarded read, to check the guard itself."""

    def list_everything(self) -> list[str]:
        """Read without a visibility."""
        ...

    def list_defaulted(self, *, visibility: Visibility = _NOTHING) -> int:
        """Read whose visibility can be left out."""
        ...

    def list_positional(self, visibility: Visibility) -> int:
        """Read whose visibility can be passed by position."""
        ...


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("list_everything", "list_everything reads without a visibility"),
        ("list_defaulted", "list_defaulted: visibility has a default"),
        ("list_positional", "list_positional: visibility is not keyword"),
    ],
)
def test_guard_flags_an_unguarded_read(name: str, expected: str) -> None:
    """Ensure a read without a required keyword visibility is flagged."""
    methods = port_methods(_LeakyStore)

    problem = guard_problem(name, methods[name])

    assert problem is not None and problem.startswith(expected)
