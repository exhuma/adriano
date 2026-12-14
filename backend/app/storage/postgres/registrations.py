"""
Source-registration queries of the PostgreSQL store.

Reads return only registrations of namespaces the caller sees fully
(:func:`~app.storage.postgres.visibility_sql.fully_visible`), except
:func:`registration_namespaces` and :func:`stored_namespaces`, which
return ids only, for system callers.

The sync works on one namespace; the caller holds its sync lock
(:meth:`app.storage.postgres.store.PostgresCatalogStore.sync_registrations`).

Public API: :func:`sync_registrations`,
:func:`registration_namespaces`, :func:`get_registration`,
:func:`list_registrations`, :func:`stored_namespaces`,
:func:`update_poll_status`.
"""

import datetime
from collections.abc import Collection, Sequence
from typing import Any

from sqlalchemy import Table, case, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.frontmatter import JsonValue
from app.domain.visibility import Visibility
from app.storage.port import PollStatus, Registration, RegistrationConfig
from app.storage.postgres import convert
from app.storage.postgres.models import SourceRegistrationRow
from app.storage.postgres.visibility_sql import fully_visible

REGISTRATION: Table = SourceRegistrationRow.__table__  # type: ignore[assignment]

#: ``config_error`` set on registrations no longer in the configuration.
REMOVED_FROM_CONFIG = "registration is no longer in catalog.yaml"


def _status_on_sync(enabled: bool) -> Any:
    """
    Compute ``last_status`` for a synced, already stored registration.

    :param enabled: Whether the configured entry is valid.
    :returns: ``'disabled'`` for invalid entries; a previously disabled
        valid entry restarts at ``'never'``; otherwise unchanged.
    """
    if not enabled:
        return PollStatus.DISABLED.value
    return case(
        (
            REGISTRATION.c.last_status == PollStatus.DISABLED.value,
            PollStatus.NEVER.value,
        ),
        else_=REGISTRATION.c.last_status,
    )


def sync_registrations(
    session: Session,
    namespace: str,
    registrations: Sequence[RegistrationConfig],
) -> None:
    """
    Make the stored registrations of one namespace match the config.

    The namespace of a stored registration is never updated: an upsert
    of an id stored in another namespace changes nothing. Only rows of
    *namespace* are disabled.

    :param session: Unit-of-work session.
    :param namespace: The namespace to sync.
    :param registrations: Its configured registrations.
    :raises ValueError: If a registration names another namespace.
    """
    strays = sorted(r.id for r in registrations if r.namespace != namespace)
    if strays:
        raise ValueError(
            f"registrations {strays} are not in namespace {namespace!r}"
        )
    for item in registrations:
        stmt = insert(REGISTRATION).values(
            id=item.id,
            namespace=item.namespace,
            type=item.type,
            config=dict(item.config),
            enabled=item.enabled,
            config_error=item.config_error,
            last_status=(
                PollStatus.NEVER if item.enabled else PollStatus.DISABLED
            ).value,
        )
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "type": stmt.excluded.type,
                    "config": stmt.excluded.config,
                    "enabled": stmt.excluded.enabled,
                    "config_error": stmt.excluded.config_error,
                    "last_status": _status_on_sync(item.enabled),
                },
                where=REGISTRATION.c.namespace == stmt.excluded.namespace,
            )
        )
    configured = [item.id for item in registrations]
    session.execute(
        update(REGISTRATION)
        .where(
            REGISTRATION.c.namespace == namespace,
            REGISTRATION.c.id.not_in(configured),
        )
        .values(
            enabled=False,
            config_error=REMOVED_FROM_CONFIG,
            last_status=PollStatus.DISABLED.value,
        )
    )


def registration_namespaces(
    session: Session, ids: Collection[str]
) -> dict[str, str]:
    """
    Look up the stored namespace of each given registration id.

    :param session: Unit-of-work session.
    :param ids: Registration ids.
    :returns: Namespace by id, for the ids that are stored.
    """
    stmt = select(REGISTRATION.c.id, REGISTRATION.c.namespace).where(
        REGISTRATION.c.id.in_(list(ids))
    )
    return {row.id: row.namespace for row in session.execute(stmt)}


def get_registration(
    session: Session, source_id: str, visibility: Visibility
) -> Registration | None:
    """
    Fetch one visible registration.

    :param session: Unit-of-work session.
    :param source_id: Registration id.
    :param visibility: What the caller may see.
    :returns: The registration, or ``None`` (also when it is hidden).
    """
    stmt = select(REGISTRATION).where(
        REGISTRATION.c.id == source_id,
        fully_visible(REGISTRATION.c.namespace, visibility),
    )
    row = session.execute(stmt).mappings().first()
    return None if row is None else convert.registration(row)


def list_registrations(
    session: Session, visibility: Visibility
) -> list[Registration]:
    """
    List the visible registrations ordered by id.

    :param session: Unit-of-work session.
    :param visibility: What the caller may see.
    :returns: The registrations.
    """
    stmt = (
        select(REGISTRATION)
        .where(fully_visible(REGISTRATION.c.namespace, visibility))
        .order_by(REGISTRATION.c.id)
    )
    rows = session.execute(stmt).mappings()
    return [convert.registration(row) for row in rows]


def stored_namespaces(session: Session) -> frozenset[str]:
    """
    List the namespaces of every stored registration.

    :param session: Unit-of-work session.
    :returns: The namespace ids.
    """
    stmt = select(REGISTRATION.c.namespace).distinct()
    return frozenset(session.execute(stmt).scalars())


def update_poll_status(
    session: Session,
    source_id: str,
    status: PollStatus,
    attempted_at: datetime.datetime,
    error: JsonValue,
) -> None:
    """
    Record the outcome of a poll.

    :param session: Unit-of-work session.
    :param source_id: Registration id.
    :param status: Poll outcome.
    :param attempted_at: When the poll started.
    :param error: Error details, or ``None``.
    :raises LookupError: If the registration does not exist.
    """
    values: dict[str, Any] = {
        "last_attempt_at": attempted_at,
        "last_status": status.value,
        "last_error": error,
    }
    if status is PollStatus.OK:
        values["last_success_at"] = attempted_at
    result = session.execute(
        update(REGISTRATION)
        .where(REGISTRATION.c.id == source_id)
        .values(values)
        .returning(REGISTRATION.c.id)
    )
    if result.first() is None:
        raise LookupError(f"unknown registration {source_id!r}")
