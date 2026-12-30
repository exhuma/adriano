"""
Request and response models of sources, push tokens, runners and facets.

Field names of what is only shown match the
:mod:`app.services.sources_view` dataclasses (``from_attributes=True``).
"""

import datetime
import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.storage.port import SyncActivity, SyncStatus


class SourceProblemOut(BaseModel):
    """Something the latest sync found."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    subject: str
    message: str


class SourceOut(BaseModel):
    """How one source is doing."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    space: str
    name: str
    adapter: str = Field(description="`git`, `gitlab` or `folder`.")
    activity: SyncActivity
    waiting_for_runner: bool = Field(
        description="A sync has been waiting for minutes: probably no "
        "runner can read this source."
    )
    last_attempt_at: datetime.datetime | None
    last_success_at: datetime.datetime | None
    last_status: SyncStatus = Field(
        description="`partial`: the source was read, with problems."
    )
    problems: list[SourceProblemOut] | None = Field(
        description="Null unless the caller manages the space."
    )
    stale: bool
    not_indexed_count: int


class _Body(BaseModel):
    """A request body; unknown fields are refused."""

    model_config = ConfigDict(extra="forbid")


class NoCredentialIn(_Body):
    """The source can be read without an access token."""

    kind: Literal["none"]


class RunnerCredentialIn(_Body):
    """An access token that only the runner knows, by its name there."""

    kind: Literal["runner"]
    name: str


class StoredCredentialIn(_Body):
    """An access token that is stored encrypted."""

    kind: Literal["stored"]
    token: Annotated[str, Field(min_length=1, max_length=4000, repr=False)]


type CredentialIn = Annotated[
    NoCredentialIn | RunnerCredentialIn | StoredCredentialIn,
    Field(discriminator="kind"),
]


class SourceChangeIn(_Body):
    """What a manager can change about a source."""

    name: str
    settings: dict[str, Any] = Field(
        description="`git`: url, ref, path. `gitlab`: url, groups, "
        "projects, ref, path. `folder`: folder, path."
    )
    credential: CredentialIn | None = Field(
        default=None, description="Null keeps the present one."
    )
    runner_id: uuid.UUID | None = Field(
        default=None, description="Null: any runner that can read it."
    )
    interval_seconds: int = Field(
        default=300, ge=60, le=30 * 24 * 3600, description="Between two syncs."
    )


class SourceIn(SourceChangeIn):
    """A new source."""

    adapter: Literal["git", "gitlab", "folder"]


class CredentialOut(BaseModel):
    """How a source is read; never the token itself."""

    kind: Literal["none", "runner", "stored"]
    name: str | None = Field(
        description="Name of the token at the runner, for `runner`."
    )


class ManagedSourceOut(SourceOut):
    """A source as its managers see it."""

    settings: dict[str, Any]
    credential: CredentialOut
    runner_id: uuid.UUID | None
    interval_seconds: int


class SourceOrderIn(_Body):
    """The new order of the sources."""

    order: list[uuid.UUID] = Field(
        description="Every source of the space once."
    )


class NameIn(_Body):
    """The name of a new push token or runner."""

    name: str


class PushTokenOut(BaseModel):
    """A push token, without its value."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime.datetime
    last_used_at: datetime.datetime | None


class NewPushTokenOut(PushTokenOut):
    """A new push token with its value, which can't be read again."""

    token: str


class RunnerOut(BaseModel):
    """A runner and what it can read."""

    id: uuid.UUID
    name: str
    shared: bool = Field(description="Whether it works for every space.")
    built_in: bool = Field(description="Whether it is part of Adriano.")
    online: bool = Field(description="Whether it asked for work lately.")
    created_at: datetime.datetime
    last_seen_at: datetime.datetime | None
    adapters: list[str]
    hosts: list[str] = Field(description="Servers it may read from.")
    folders: list[str]
    credentials: list[str] = Field(description="Names of access tokens.")


class NewRunnerOut(RunnerOut):
    """A new runner with its token, which can't be read again."""

    token: str


class FacetProjectOut(BaseModel):
    """Record count of one project within a source."""

    model_config = ConfigDict(from_attributes=True)

    project: str
    count: int


class FacetSourceOut(BaseModel):
    """One source's projects, for the filter select."""

    model_config = ConfigDict(from_attributes=True)

    space: str
    source_id: uuid.UUID
    source: str
    count: int
    projects: list[FacetProjectOut]


class FacetSpaceOut(BaseModel):
    """One space with its record count, for the filter select."""

    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str
    count: int


class FacetsOut(BaseModel):
    """Filter options for the search UI."""

    model_config = ConfigDict(from_attributes=True)

    spaces: list[FacetSpaceOut]
    sources: list[FacetSourceOut]
