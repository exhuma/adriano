"""
Request and response models of spaces, their people and invitations.

The models of sources and runners are in :mod:`app.schemas.sources`.
"""

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.auth.access import Permission
from app.domain.space_settings import SpaceVisibility


class ReviewerOut(BaseModel):
    """Whether the caller may record approval decisions, and why."""

    model_config = ConfigDict(from_attributes=True)

    eligible: bool
    reason: str


class SpaceOut(BaseModel):
    """A space the caller sees, and what they may do in it."""

    slug: str = Field(description="Short name, used in every address.")
    name: str
    description: str
    visibility: SpaceVisibility = Field(
        description="Who reads the space besides its members: nobody, "
        "everybody signed in, or everybody the published records only."
    )
    approval_required: bool
    allow_self_approval: bool = Field(
        description="Whether authors may decide their own work."
    )
    accepts_shared_runners: bool | None = Field(
        description="Null unless the caller manages the space."
    )
    permissions: list[Permission] = Field(
        description="What the caller may do; empty for a public space "
        "that the caller sees at the published level."
    )
    reviewer: ReviewerOut


class _Body(BaseModel):
    """A request body; unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")


class SpaceIn(_Body):
    """A new space."""

    slug: str = Field(
        description="1 to 63 lower-case letters, digits and hyphens; can "
        "never be changed or used again."
    )
    name: str
    description: str = ""


class SpaceChangeIn(_Body):
    """Everything a manager can change about a space."""

    name: str
    description: str
    accepts_shared_runners: bool
    visibility: SpaceVisibility
    approval_required: bool
    allow_self_approval: bool


class PermissionsIn(_Body):
    """The permissions to give; they replace the present ones."""

    permissions: list[Permission] = Field(min_length=1)


class RoleIn(PermissionsIn):
    """A role of the identity provider and what it may do."""

    role: str


class InvitationIn(PermissionsIn):
    """A new invitation."""

    note: str = Field(default="", description="For the managers only.")


class TokenIn(_Body):
    """The secret part of an invitation link."""

    token: str = Field(max_length=200)


class ManagerIn(_Body):
    """The person who becomes a manager."""

    user_id: str = Field(min_length=1, max_length=255)
    display_name: str = Field(min_length=1, max_length=200)


class MemberOut(BaseModel):
    """A person in a space."""

    user_id: str
    display_name: str
    permissions: list[Permission]
    joined_at: datetime.datetime


class RoleOut(BaseModel):
    """A linked role."""

    model_config = ConfigDict(from_attributes=True)

    role: str
    permissions: list[Permission]


class InvitationOut(BaseModel):
    """An open invitation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    note: str
    permissions: list[Permission]
    expires_at: datetime.datetime


class NewInvitationOut(InvitationOut):
    """A new invitation with its secret, which can't be read again."""

    token: str
    path: str = Field(description="The page of the web UI to send around.")


class InvitedToOut(BaseModel):
    """What an invitation offers."""

    slug: str
    name: str
    description: str
    permissions: list[Permission]
    expires_at: datetime.datetime
