"""
Routes for spaces and the people in them.

- ``GET /spaces``, ``GET /spaces/{space}``: what the caller sees, also
  without signing in (ADR 0028);
- ``POST /spaces``, ``PUT`` and ``DELETE /spaces/{space}``;
- ``/spaces/{space}/members``, ``/roles`` and ``/invitations``;
- ``POST /invitations/lookup`` and ``/invitations/accept``: the token of
  an invitation is sent in the body, so that no log records it;
- ``POST /spaces/{space}/managers``: an admin appoints a manager for an
  abandoned space.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from purveyor.identity import Principal as LibraryUser
from purveyor.spaces.models import Invitation, Member
from sqlalchemy import select

from app.auth.access import CallerAccess, Permission, SpaceAccess
from app.auth.deps import Caller, get_caller
from app.config import Settings, get_settings
from app.domain.approval import NOT_SIGNED_IN_REASON, Policy
from app.domain.space_settings import SpaceSettings, SpaceVisibility
from app.errors import ConflictError, ForbiddenError, UnknownOrHiddenError
from app.routers.management import (
    RESPONSES,
    Person,
    Reader,
    Services,
    SpaceSlug,
)
from app.schemas.spaces import (
    InvitationIn,
    InvitationOut,
    InvitedToOut,
    ManagerIn,
    MemberOut,
    NewInvitationOut,
    PermissionsIn,
    ReviewerOut,
    RoleIn,
    RoleOut,
    SpaceChangeIn,
    SpaceIn,
    SpaceOut,
    TokenIn,
)
from app.spaces.library import Library
from app.spaces.settings import (
    read_settings,
    space_as_seen_by,
    write_settings,
)
from app.storage.postgres.models import DecisionEventRow

router = APIRouter(prefix="/api/v1", tags=["spaces"], responses=RESPONSES)


def space_out(space: SpaceAccess, *, in_person: bool) -> SpaceOut:
    """
    Describe a space for the caller.

    :param space: The space as the caller sees it.
    :param in_person: Whether the caller is a person; only they decide.
    :returns: The response.
    """
    managed = Permission.MANAGE in space.permissions
    return SpaceOut(
        slug=space.slug,
        name=space.name,
        description=space.description,
        visibility=space.settings.visibility,
        approval_required=space.settings.policy.required,
        allow_self_approval=space.settings.policy.allow_self_approval,
        accepts_shared_runners=(
            space.accepts_shared_runners if managed else None
        ),
        permissions=sorted(space.permissions),
        reviewer=ReviewerOut.model_validate(space.reviewer())
        if in_person
        else ReviewerOut(eligible=False, reason=NOT_SIGNED_IN_REASON),
    )


def visible_spaces(caller: Caller) -> list[SpaceOut]:
    """
    Describe every space the caller sees.

    :param caller: The caller.
    :returns: The spaces by short name.
    """
    return [
        space_out(space, in_person=caller.decider is not None)
        for space in caller.access.spaces
    ]


def may_create_spaces(user: LibraryUser, settings: Settings) -> bool:
    """
    Tell whether a person may create spaces.

    :param user: The person.
    :param settings: Application settings.
    :returns: ``True`` without ``ADRIANO_SPACE_CREATOR_ROLES`` or with one
        of these roles.
    """
    wanted = settings.space_creator_roles
    return not wanted or not wanted.isdisjoint(user.roles)


def _seen(library: Library, user: LibraryUser, slug: str) -> SpaceOut:
    """
    Describe a space after a change.

    :param library: The services.
    :param user: The person who changed it.
    :param slug: Short name of the space.
    :returns: The response.
    """
    space = library.spaces.get(user, slug)
    held = library.spaces.permissions(user, space.id)
    return space_out(
        space_as_seen_by(library.session, space, held), in_person=True
    )


@router.get("/spaces")
def list_spaces(caller: Caller = Depends(get_caller)) -> list[SpaceOut]:
    """
    List the spaces the caller sees.

    :param caller: The caller, signed in or anonymous.
    :returns: The spaces by short name.
    """
    return visible_spaces(caller)


@router.get("/spaces/{space}")
def get_space(
    space: SpaceSlug, caller: Caller = Depends(get_caller)
) -> SpaceOut:
    """
    Describe one space.

    :param space: Short name of the space.
    :param caller: The caller, signed in or anonymous.
    :returns: The space.
    :raises UnknownOrHiddenError: If the caller doesn't see it.
    """
    access: CallerAccess = caller.access
    found = access.space(space)
    if found is None:
        raise UnknownOrHiddenError(
            f"there is no space {space!r}", code="not_found"
        )
    return space_out(found, in_person=caller.decider is not None)


@router.post("/spaces", status_code=201)
def create_space(
    body: SpaceIn,
    user: Person,
    library: Services,
    settings: Settings = Depends(get_settings),
) -> SpaceOut:
    """
    Create a space; its creator gets every permission.

    :param body: The new space.
    :param user: The person.
    :param library: The services.
    :param settings: Application settings (who may create spaces).
    :returns: The space.
    :raises ForbiddenError: If the person may not create spaces.
    """
    if not may_create_spaces(user, settings):
        raise ForbiddenError("you may not create spaces", code="forbidden")
    space = library.spaces.create(
        user, slug=body.slug, name=body.name, description=body.description
    )
    write_settings(library.session, space.id, SpaceSettings())
    return _seen(library, user, body.slug)


@router.put("/spaces/{space}")
def change_space(
    space: SpaceSlug, body: SpaceChangeIn, user: Person, library: Services
) -> SpaceOut:
    """
    Change the name, the runners and the settings of a space.

    :param space: Short name of the space.
    :param body: Everything that can change.
    :param user: A manager; to open the space, also an admin.
    :param library: The services.
    :returns: The space.
    """
    _require_opening(library, user, space, body.visibility)
    changed = library.spaces.update(
        user,
        space,
        name=body.name,
        description=body.description,
        accepts_shared_runners=body.accepts_shared_runners,
    )
    policy = Policy(
        required=body.approval_required,
        allow_self_approval=body.allow_self_approval,
    )
    write_settings(
        library.session,
        changed.id,
        SpaceSettings(visibility=body.visibility, policy=policy),
    )
    return _seen(library, user, space)


@router.delete("/spaces/{space}", status_code=204)
def delete_space(space: SpaceSlug, user: Person, library: Services) -> None:
    """
    Delete a space with its sources and records.

    :param space: Short name of the space.
    :param user: A manager.
    :param library: The services.
    :raises ConflictError: If somebody has accepted or rejected an ADR in
        the space: verdicts are never deleted.
    """
    library.spaces.managed(user, space)
    verdict = (
        select(DecisionEventRow.id)
        .where(DecisionEventRow.space == space)
        .limit(1)
    )
    if library.session.scalar(verdict) is not None:
        raise ConflictError(
            "this space can't be deleted: its ADRs have been accepted or "
            "rejected, and these verdicts are kept for good",
            code="space_has_verdicts",
        )
    library.spaces.delete(user, space)


def _member(member: Member) -> MemberOut:
    """
    Describe a member.

    :param member: The stored member.
    :returns: The response.
    """
    return MemberOut(
        user_id=member.subject,
        display_name=member.display_name,
        permissions=[Permission(p) for p in member.permissions],
        joined_at=member.joined_at,
    )


@router.get("/spaces/{space}/members")
def list_members(
    space: SpaceSlug, user: Reader, library: Services
) -> list[MemberOut]:
    """
    List the people of a space, for everybody with a permission in it.

    :param space: Short name of the space.
    :param user: The caller.
    :param library: The services.
    :returns: The people by name.
    """
    return [_member(m) for m in library.spaces.members(user, space)]


@router.put("/spaces/{space}/members/{user_id}")
def change_member(
    space: SpaceSlug,
    user_id: str,
    body: PermissionsIn,
    user: Person,
    library: Services,
) -> MemberOut:
    """
    Replace the permissions of a member.

    :param space: Short name of the space.
    :param user_id: Id of the member.
    :param body: The new permissions.
    :param user: A manager.
    :param library: The services.
    :returns: The member.
    """
    return _member(
        library.spaces.set_member_permissions(
            user, space, user_id, body.permissions
        )
    )


@router.delete("/spaces/{space}/members/{user_id}", status_code=204)
def remove_member(
    space: SpaceSlug, user_id: str, user: Person, library: Services
) -> None:
    """
    Remove a member. Everybody may remove themselves.

    :param space: Short name of the space.
    :param user_id: Id of the member.
    :param user: A manager, or the member.
    :param library: The services.
    """
    library.spaces.remove_member(user, space, user_id)


@router.get("/spaces/{space}/roles")
def list_roles(
    space: SpaceSlug, user: Reader, library: Services
) -> list[RoleOut]:
    """
    List the linked roles, for everybody with a permission in the space.

    :param space: Short name of the space.
    :param user: The caller.
    :param library: The services.
    :returns: The roles by name.
    """
    return [
        RoleOut.model_validate(grant)
        for grant in library.spaces.role_grants(user, space)
    ]


def _require_opening(
    library: Library, user: LibraryUser, slug: str, wanted: SpaceVisibility
) -> None:
    """
    Check that a person may let others than its people read a space.

    What such a space holds shows up in the search of everybody, so that
    needs an admin of the instance. Every manager can close it, and
    change other settings of an open one.

    :param library: The services.
    :param user: The person.
    :param slug: Short name of the space.
    :param wanted: The new visibility.
    :raises ForbiddenError: For a manager who is no admin.
    """
    if user.is_admin or wanted is SpaceVisibility.MEMBERS:
        return
    space = library.spaces.managed(user, slug)
    if wanted is not read_settings(library.session, space.id).visibility:
        raise ForbiddenError(
            "only an administrator who manages the space may open it to others",
            code="forbidden",
        )


def _require_linking(library: Library, user: LibraryUser, slug: str) -> None:
    """
    Check that a person may change which roles give access to a space.

    A linked role gives permissions to people who are not asked, so that
    needs an admin of the instance.

    :param library: The services.
    :param user: The person.
    :param slug: Short name of the space.
    :raises ForbiddenError: For a manager who is no admin.
    """
    library.spaces.managed(user, slug)
    if not user.is_admin:
        raise ForbiddenError(
            "only an administrator who manages the space may link roles",
            code="forbidden",
        )


@router.put("/spaces/{space}/roles")
def link_role(
    space: SpaceSlug, body: RoleIn, user: Person, library: Services
) -> RoleOut:
    """
    Give everybody with a role these permissions, replacing older ones.

    :param space: Short name of the space.
    :param body: The role and its permissions.
    :param user: A manager who is an admin of the instance.
    :param library: The services.
    :returns: The linked role.
    """
    _require_linking(library, user, space)
    return RoleOut.model_validate(
        library.spaces.link_role(user, space, body.role, body.permissions)
    )


@router.delete("/spaces/{space}/roles", status_code=204)
def unlink_role(
    space: SpaceSlug,
    role: Annotated[str, Query(description="Name of the role.")],
    user: Person,
    library: Services,
) -> None:
    """
    Take the permissions of a role away.

    :param space: Short name of the space.
    :param role: Name of the role; it may contain slashes.
    :param user: A manager who is an admin of the instance.
    :param library: The services.
    """
    _require_linking(library, user, space)
    library.spaces.unlink_role(user, space, role)


@router.get("/spaces/{space}/invitations")
def list_invitations(
    space: SpaceSlug, user: Person, library: Services
) -> list[InvitationOut]:
    """
    List the open invitations.

    :param space: Short name of the space.
    :param user: A manager.
    :param library: The services.
    :returns: The invitations, those that end soon first.
    """
    return [
        InvitationOut.model_validate(invitation)
        for invitation in library.spaces.invitations(user, space)
    ]


@router.post("/spaces/{space}/invitations", status_code=201)
def invite(
    space: SpaceSlug, body: InvitationIn, user: Person, library: Services
) -> NewInvitationOut:
    """
    Create an invitation that works once.

    :param space: Short name of the space.
    :param body: What it offers.
    :param user: A manager.
    :param library: The services.
    :returns: The invitation with its token, shown only here.
    """
    invitation, token = library.spaces.invite(
        user, space, body.permissions, note=body.note
    )
    return NewInvitationOut(
        **InvitationOut.model_validate(invitation).model_dump(),
        token=token,
        # A fragment is never sent to the server, so no log records it.
        path=f"/invitation#{token}",
    )


@router.delete("/spaces/{space}/invitations/{invitation_id}", status_code=204)
def withdraw_invitation(
    space: SpaceSlug, invitation_id: uuid.UUID, user: Person, library: Services
) -> None:
    """
    Withdraw an invitation; its token stops working.

    :param space: Short name of the space.
    :param invitation_id: Id of the invitation.
    :param user: A manager.
    :param library: The services.
    """
    library.spaces.withdraw_invitation(user, space, invitation_id)


@router.post("/invitations/lookup")
def look_at_invitation(
    body: TokenIn, _user: Person, library: Services
) -> InvitedToOut:
    """
    Tell what an invitation offers, before it is accepted.

    :param body: The token of the invitation.
    :param _user: The person; they must be signed in.
    :param library: The services.
    :returns: The space and the permissions.
    """
    space, invitation = library.spaces.invited_to(body.token)
    offered: Invitation = invitation
    return InvitedToOut(
        slug=space.slug,
        name=space.name,
        description=space.description,
        permissions=[Permission(p) for p in offered.permissions],
        expires_at=offered.expires_at,
    )


@router.post("/invitations/accept")
def accept_invitation(
    body: TokenIn, user: Person, library: Services
) -> SpaceOut:
    """
    Become a member of the space.

    :param body: The token of the invitation.
    :param user: The person.
    :param library: The services.
    :returns: The space.
    """
    space = library.spaces.accept_invitation(user, body.token)
    return _seen(library, user, space.slug)


@router.post("/spaces/{space}/managers", status_code=204)
def appoint_manager(
    space: SpaceSlug, body: ManagerIn, user: Person, library: Services
) -> None:
    """
    Give an abandoned space a new manager; only for admins.

    :param space: Short name of the space.
    :param body: Who becomes a manager.
    :param user: An admin of the instance.
    :param library: The services.
    """
    library.spaces.appoint_manager(
        user, space, subject=body.user_id, display_name=body.display_name
    )
