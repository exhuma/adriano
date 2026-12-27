"""Response models of ``GET /api/v1/me``."""

from pydantic import BaseModel, ConfigDict, Field

from app.config_access import Permission


class ReviewerOut(BaseModel):
    """Whether the caller may record approval decisions, and why."""

    model_config = ConfigDict(from_attributes=True)

    eligible: bool
    reason: str


class MeNamespaceOut(BaseModel):
    """A namespace the caller has a grant on or that is public."""

    id: str
    title: str
    public: bool = Field(
        description="Whether callers who cannot read it, signed-out "
        "visitors included, see its published records."
    )
    permissions: list[Permission] = Field(
        description="The caller's permissions on this namespace."
    )
    reviewer: ReviewerOut = Field(
        description="Whether the caller may decide in this namespace: "
        "needs read and eligibility under its approval policy."
    )


class MeOut(BaseModel):
    """The caller, signed in or anonymous, and what they may do."""

    signed_in: bool = Field(
        description="False for an anonymous caller: no "
        "identity, no roles, and only the public namespaces."
    )
    id: str | None = Field(
        description="Adriano's own id of the user; null when not signed in."
    )
    display: str | None = Field(description="Null when not signed in.")
    email: str | None = Field(
        description="Verified email; null when not signed in or unknown."
    )
    roles: list[str]
    namespaces: list[MeNamespaceOut] = Field(
        description="Every namespace the caller has a grant on, and "
        "every public one, in configuration order."
    )
