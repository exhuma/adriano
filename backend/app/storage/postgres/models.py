"""
SQLAlchemy ORM models of the PostgreSQL catalog store.

The schema is owned by the Alembic migrations (``alembic/versions``);
these classes only mirror it for querying and are never used to create
tables outside tests. Triggers (search vector, append-only decisions)
and column comments live in the migration only. The tables of spaces and
sources belong to the ``purveyor`` library.
"""

import datetime
import uuid
from typing import Any

from purveyor.sources.models import Source
from purveyor.spaces.models import Space
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

_UUID_DEFAULT = text("gen_random_uuid()")


def _now_column() -> Mapped[datetime.datetime]:
    """
    Build a non-null ``timestamptz`` column defaulting to ``now()``.

    :returns: The mapped column.
    """
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class SpaceSettingsRow(Base):
    """What the managers of a space decide; no row means the defaults."""

    __tablename__ = "space_settings"
    __table_args__ = (
        CheckConstraint(
            "visibility IN ('members', 'signed_in', 'public')",
            name="ck_space_settings_visibility",
        ),
    )

    space_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey(Space.id, ondelete="CASCADE"), primary_key=True
    )
    visibility: Mapped[str] = mapped_column(Text, nullable=False)
    approval_required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    allow_self_approval: Mapped[bool] = mapped_column(Boolean, nullable=False)


class RevisionRow(Base):
    """An immutable content-addressed snapshot."""

    __tablename__ = "revision"

    digest: Mapped[str] = mapped_column(Text, primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = _now_column()


def _source_id_column(*, primary_key: bool = False) -> Mapped[uuid.UUID]:
    """
    Build the reference of a row that goes with its source.

    :param primary_key: Whether the column is part of the primary key.
    :returns: The mapped column.
    """
    return mapped_column(
        ForeignKey(Source.id, ondelete="CASCADE"),
        primary_key=primary_key,
        nullable=False,
    )


class RecordRow(Base):
    """A published or candidate ADR row, keyed by space and UUID."""

    __tablename__ = "record"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('published', 'candidate')", name="ck_record_kind"
        ),
        CheckConstraint(
            "title_source IN ('frontmatter', 'h1', 'filename')",
            name="ck_record_title_source",
        ),
        CheckConstraint(
            "record_kind IN ('decision', 'erratum')",
            name="ck_record_record_kind",
        ),
        Index(
            "uq_record_published_uuid",
            "space",
            "adr_uuid",
            unique=True,
            postgresql_where=text("kind = 'published'"),
        ),
        Index("ix_record_location", "source_id", "project", "path"),
        Index("ix_record_search", "search", postgresql_using="gin"),
        Index(
            "ix_record_links_corrects",
            text("(links ->> 'corrects')"),
            postgresql_where=text("(links ->> 'corrects') IS NOT NULL"),
        ),
    )

    space: Mapped[str] = mapped_column(Text, primary_key=True)
    adr_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    ref: Mapped[str] = mapped_column(Text, primary_key=True)
    source_id: Mapped[uuid.UUID] = _source_id_column()
    project: Mapped[str] = mapped_column(Text, nullable=False)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    digest: Mapped[str] = mapped_column(
        Text, ForeignKey("revision.digest"), nullable=False
    )
    previous_digest: Mapped[str | None] = mapped_column(
        Text, ForeignKey("revision.digest")
    )
    change_token: Mapped[str | None] = mapped_column(Text)
    metadata_: Mapped[Any] = mapped_column("metadata", JSONB, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    title_source: Mapped[str] = mapped_column(Text, nullable=False)
    decision_date: Mapped[datetime.date | None] = mapped_column(Date)
    decision_date_inferred: Mapped[bool] = mapped_column(
        Boolean, nullable=False
    )
    record_kind: Mapped[str] = mapped_column(Text, nullable=False)
    draft: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    links: Mapped[Any] = mapped_column(JSONB, nullable=False)
    rendered_html: Mapped[str] = mapped_column(Text, nullable=False)
    erratum: Mapped[Any] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    issues: Mapped[Any] = mapped_column(JSONB, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(Text)
    search: Mapped[str] = mapped_column(TSVECTOR, nullable=False)
    first_seen_at: Mapped[datetime.datetime] = _now_column()
    updated_at: Mapped[datetime.datetime] = _now_column()
    last_seen_at: Mapped[datetime.datetime] = _now_column()


class DecisionEventRow(Base):
    """An append-only formal decision on one ADR and digest."""

    __tablename__ = "decision_event"
    __table_args__ = (
        CheckConstraint(
            "action IN ('accepted', 'rejected')",
            name="ck_decision_event_action",
        ),
        UniqueConstraint(
            "space",
            "adr_uuid",
            "digest",
            name="uq_decision_event_space_uuid_digest",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT
    )
    space: Mapped[str] = mapped_column(
        Text, ForeignKey(Space.slug, ondelete="RESTRICT"), nullable=False
    )
    adr_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    digest: Mapped[str] = mapped_column(
        Text, ForeignKey("revision.digest"), nullable=False
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[str] = mapped_column(Text, nullable=False)
    actor_display: Mapped[str | None] = mapped_column(Text)
    actor_email: Mapped[str | None] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    provenance: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = _now_column()


class NotIndexedRow(Base):
    """A document intake found but could not index, keyed by location."""

    __tablename__ = "not_indexed"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('sync', 'push')", name="ck_not_indexed_origin"
        ),
    )

    source_id: Mapped[uuid.UUID] = _source_id_column(primary_key=True)
    space: Mapped[str] = mapped_column(Text, nullable=False)
    project: Mapped[str] = mapped_column(Text, primary_key=True)
    path: Mapped[str] = mapped_column(Text, primary_key=True)
    ref: Mapped[str] = mapped_column(Text, primary_key=True)
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    reasons: Mapped[Any] = mapped_column(JSONB, nullable=False)
    digest: Mapped[str | None] = mapped_column(
        Text, ForeignKey("revision.digest")
    )
    holder_uuid: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    change_token: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    first_seen_at: Mapped[datetime.datetime] = _now_column()
    last_seen_at: Mapped[datetime.datetime] = _now_column()


class PushTokenRow(Base):
    """A token a CI job pushes candidates to one source with."""

    __tablename__ = "push_token"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_push_token_token_hash"),
        Index("ix_push_token_source_id", "source_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT
    )
    source_id: Mapped[uuid.UUID] = _source_id_column()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = _now_column()
    last_used_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class PushDeliveryRow(Base):
    """An accepted push that named a delivery id."""

    __tablename__ = "push_delivery"

    source_id: Mapped[uuid.UUID] = _source_id_column(primary_key=True)
    delivery_id: Mapped[str] = mapped_column(Text, primary_key=True)
    result: Mapped[Any] = mapped_column(JSONB, nullable=False)
    received_at: Mapped[datetime.datetime] = _now_column()
