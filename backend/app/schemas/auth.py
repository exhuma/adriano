"""
Request and response models for identity, sessions and poll triggers.

- :class:`MeOut` / :class:`MeNamespaceOut` -- ``GET /api/v1/me``.
- :class:`SessionOut` -- ``GET /auth/session``.
- :class:`LogoutOut` -- ``POST /auth/logout``.
- :class:`DevLoginIn` -- ``POST /auth/dev/login`` (mounted only when
  dev auth is enabled).
- :class:`DevRoleOut` / :class:`DevRoleNamespaceOut` /
  :class:`DevNamespaceReviewersOut` / :class:`DevRolesOut` -- ``GET
  /auth/dev/roles`` (mounted only when dev auth is enabled).
- :class:`PollAcceptedOut` -- ``POST /api/v1/sources/poll`` and
  ``POST /api/v1/sources/{id}/poll``.
"""

import datetime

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
        description="False for an anonymous caller (no session): no "
        "identity, no roles, and only the public namespaces."
    )
    issuer: str | None = Field(description="Null when not signed in.")
    subject: str | None = Field(description="Null when not signed in.")
    display: str | None = Field(description="Null when not signed in.")
    email: str | None = Field(
        description="Verified email; null when not signed in or unknown."
    )
    roles: list[str]
    namespaces: list[MeNamespaceOut] = Field(
        description="Every namespace the caller has a grant on, and "
        "every public one, in configuration order."
    )


class SessionOut(BaseModel):
    """Whether the browser has a usable session, and until when."""

    authenticated: bool
    expires_at: datetime.datetime | None = Field(
        default=None,
        description="When the session ends without further activity "
        "(never after its absolute expiry); omitted when not "
        "authenticated.",
    )


class LogoutOut(BaseModel):
    """Where to send the browser to end the IdP session too."""

    end_session_url: str | None


class DevLoginIn(BaseModel):
    """Identity of a dev session."""

    model_config = ConfigDict(extra="forbid")

    sub: str = Field(min_length=1, max_length=200)
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    roles: list[str] = Field(default_factory=list, max_length=50)


class DevRoleNamespaceOut(BaseModel):
    """What one role grants on one namespace."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    permissions: list[Permission]


class DevRoleOut(BaseModel):
    """One role granted access by the loaded catalog."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    permissions: list[Permission] = Field(
        description="Every permission the role grants on some namespace."
    )
    namespaces: list[DevRoleNamespaceOut] = Field(
        description="The namespaces it grants something on, in "
        "configuration order."
    )


class DevNamespaceReviewersOut(BaseModel):
    """The reviewer roles of one namespace's approval policy."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    reviewer_roles: list[str]


class DevRolesOut(BaseModel):
    """Role names of the loaded catalog, for dev sign-in presets."""

    model_config = ConfigDict(from_attributes=True)

    roles: list[DevRoleOut]
    namespaces: list[DevNamespaceReviewersOut]


class PollAcceptedOut(BaseModel):
    """An accepted background poll."""

    accepted: list[str]
    message: str
