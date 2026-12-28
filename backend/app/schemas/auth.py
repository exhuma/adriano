"""Response model of ``GET /api/v1/me``."""

from pydantic import BaseModel, Field

from app.schemas.spaces import SpaceOut


class MeOut(BaseModel):
    """The caller, signed in or anonymous, and what they may do."""

    signed_in: bool = Field(
        description="False for an anonymous caller: no "
        "identity, no roles, and only the public spaces."
    )
    id: str | None = Field(
        description="Adriano's own id of the user; null when not signed in."
    )
    display: str | None = Field(description="Null when not signed in.")
    email: str | None = Field(
        description="Verified email; null when not signed in or unknown."
    )
    roles: list[str]
    is_admin: bool = Field(
        description="Whether the caller runs the instance: manages the "
        "shared runners and appoints managers."
    )
    may_create_spaces: bool
    spaces: list[SpaceOut] = Field(
        description="Every space the caller sees, by short name."
    )
