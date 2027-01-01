"""The settings of the spaces, and what a caller may see and do there."""

import uuid
from collections.abc import Collection

from purveyor.spaces.models import Space
from purveyor.spaces.service import SpaceService
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from turnstile.identity import Principal

from app.auth.access import (
    CallerAccess,
    Permission,
    SpaceAccess,
    space_access,
)
from app.domain.approval import Policy
from app.domain.space_settings import SpaceSettings, SpaceVisibility
from app.spaces.library import POLICY, library_user
from app.storage.postgres.models import SpaceSettingsRow

__all__ = ["load_access", "space_as_seen_by", "write_settings"]


def _settings(row: SpaceSettingsRow | None) -> SpaceSettings:
    """
    Convert a stored row.

    :param row: The row of a space, if it has one.
    :returns: The settings; the defaults without a row.
    """
    if row is None:
        return SpaceSettings()
    return SpaceSettings(
        visibility=SpaceVisibility(row.visibility),
        policy=Policy(
            required=row.approval_required,
            allow_self_approval=row.allow_self_approval,
        ),
    )


def _seen(
    space: Space, settings: SpaceSettings, permissions: frozenset[Permission]
) -> SpaceAccess:
    """
    Describe a space as a caller sees it.

    :param space: The space.
    :param settings: Its settings.
    :param permissions: What the caller may do in it.
    :returns: The view.
    """
    return SpaceAccess(
        slug=space.slug,
        name=space.name,
        description=space.description,
        settings=settings,
        accepts_shared_runners=space.accepts_shared_runners,
        permissions=permissions,
    )


def space_as_seen_by(
    session: Session, space: Space, held: Collection[str]
) -> SpaceAccess:
    """
    Describe a space to somebody with a permission in it.

    :param session: The session.
    :param space: The space.
    :param held: The permissions the space gives the person.
    :returns: The view.
    """
    settings = read_settings(session, space.id)
    permissions = space_access(held, settings, signed_in=True)
    return _seen(space, settings, permissions or frozenset())


def read_settings(session: Session, space_id: uuid.UUID) -> SpaceSettings:
    """
    Read the present settings of a space.

    :param session: The session.
    :param space_id: Id of the space.
    :returns: The settings.
    """
    row = session.scalar(
        select(SpaceSettingsRow)
        .where(SpaceSettingsRow.space_id == space_id)
        .execution_options(populate_existing=True)
    )
    return _settings(row)


def write_settings(
    session: Session, space_id: uuid.UUID, settings: SpaceSettings
) -> None:
    """
    Store the settings of a space. The caller checks the permission.

    :param session: The session.
    :param space_id: Id of the space.
    :param settings: The settings.
    """
    values = {
        "visibility": settings.visibility.value,
        "approval_required": settings.policy.required,
        "allow_self_approval": settings.policy.allow_self_approval,
    }
    session.execute(
        insert(SpaceSettingsRow)
        .values(space_id=space_id, **values)
        .on_conflict_do_update(index_elements=["space_id"], set_=values)
    )


def load_access(session: Session, user: Principal | None) -> CallerAccess:
    """
    Collect the spaces a caller sees and what they may do there.

    :param session: The session.
    :param user: Who is signed in; ``None`` for an anonymous caller.
    :returns: The caller's access.
    """
    held: dict[uuid.UUID, frozenset[str]] = {}
    if user is not None:
        visible = SpaceService(session, POLICY).visible(library_user(user))
        held = {space.id: permissions for space, permissions in visible}
    rows = session.execute(
        select(Space, SpaceSettingsRow)
        .outerjoin(SpaceSettingsRow, SpaceSettingsRow.space_id == Space.id)
        .order_by(Space.slug)
    ).all()
    seen = []
    for space, row in rows:
        settings = _settings(row)
        permissions = space_access(
            held.get(space.id, ()), settings, signed_in=user is not None
        )
        if permissions is not None:
            seen.append(_seen(space, settings, permissions))
    return CallerAccess(tuple(seen), frozenset(s.slug for s, _row in rows))
