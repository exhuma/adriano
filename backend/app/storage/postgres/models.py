"""
SQLAlchemy ORM models of the PostgreSQL catalog store.

The schema is owned by the Alembic migrations (``alembic/versions``);
these classes only mirror it for querying and are never used to create
tables outside tests. Triggers (search vector, append-only decisions)
and column comments live in the migration only.

Public API: :class:`SourceRegistrationRow`, :class:`RevisionRow`,
:class:`RecordRow`, :class:`DecisionEventRow`, :class:`NotIndexedRow`,
:class:`IntakeRunRow`, :class:`PollJobRow`, :class:`IngestRunnerRow`,
:class:`AuthSessionRow`, :class:`AuthLoginRow`.
"""

import datetime
import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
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


class SourceRegistrationRow(Base):
    """A source registration synced from ``catalog.yaml``."""

    __tablename__ = "source_registration"
    __table_args__ = (
        CheckConstraint(
            "last_status IN ('never', 'ok', 'partial', 'failed', 'disabled')",
            name="ck_source_registration_last_status",
        ),
        UniqueConstraint(
            "id", "namespace", name="uq_source_registration_id_namespace"
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    namespace: Mapped[str] = mapped_column(Text, nullable=False)
    type: Mapped[str] = mapped_column(Text, nullable=False)
    config: Mapped[Any] = mapped_column(JSONB, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    config_error: Mapped[str | None] = mapped_column(Text)
    last_attempt_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    last_success_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    last_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="never"
    )
    last_error: Mapped[Any] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )


class RevisionRow(Base):
    """An immutable content-addressed snapshot."""

    __tablename__ = "revision"

    digest: Mapped[str] = mapped_column(Text, primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime.datetime] = _now_column()


def _registration_fk(table: str) -> ForeignKeyConstraint:
    """
    Build the composite foreign key to a row's registration.

    Referencing ``(id, namespace)`` keeps a row's namespace equal to the
    namespace of its registration.

    :param table: The referencing table (``record`` or ``not_indexed``).
    :returns: The constraint ``fk_<table>_registration``.
    """
    return ForeignKeyConstraint(
        ["source_id", "namespace"],
        ["source_registration.id", "source_registration.namespace"],
        name=f"fk_{table}_registration",
    )


class RecordRow(Base):
    """A published or candidate ADR row, keyed by namespace and UUID."""

    __tablename__ = "record"
    __table_args__ = (
        _registration_fk("record"),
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
            "namespace",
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

    namespace: Mapped[str] = mapped_column(Text, primary_key=True)
    adr_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    ref: Mapped[str] = mapped_column(Text, primary_key=True)
    source_id: Mapped[str] = mapped_column(Text, nullable=False)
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
            "namespace",
            "adr_uuid",
            "digest",
            name="uq_decision_event_ns_uuid_digest",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT
    )
    namespace: Mapped[str] = mapped_column(Text, nullable=False)
    adr_uuid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False
    )
    digest: Mapped[str] = mapped_column(
        Text, ForeignKey("revision.digest"), nullable=False
    )
    action: Mapped[str] = mapped_column(Text, nullable=False)
    actor_issuer: Mapped[str] = mapped_column(Text, nullable=False)
    actor_subject: Mapped[str] = mapped_column(Text, nullable=False)
    actor_display: Mapped[str | None] = mapped_column(Text)
    actor_email: Mapped[str | None] = mapped_column(Text)
    comment: Mapped[str | None] = mapped_column(Text)
    policy_id: Mapped[str] = mapped_column(Text, nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    provenance: Mapped[Any] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime.datetime] = _now_column()


class NotIndexedRow(Base):
    """A document intake found but could not index, keyed by location."""

    __tablename__ = "not_indexed"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('poll', 'push')", name="ck_not_indexed_origin"
        ),
        _registration_fk("not_indexed"),
    )

    source_id: Mapped[str] = mapped_column(Text, primary_key=True)
    namespace: Mapped[str] = mapped_column(Text, nullable=False)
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


class IntakeRunRow(Base):
    """One poll or push intake run."""

    __tablename__ = "intake_run"
    __table_args__ = (
        CheckConstraint("kind IN ('poll', 'push')", name="ck_intake_run_kind"),
        CheckConstraint(
            "status IN ('running', 'ok', 'partial', 'failed')",
            name="ck_intake_run_status",
        ),
        Index(
            "uq_intake_run_delivery",
            "source_id",
            "delivery_id",
            unique=True,
            postgresql_where=text("delivery_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT
    )
    source_id: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    identity: Mapped[Any] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    delivery_id: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime.datetime] = _now_column()
    finished_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    counts: Mapped[Any] = mapped_column(JSONB(none_as_null=True), nullable=True)
    errors: Mapped[Any] = mapped_column(JSONB(none_as_null=True), nullable=True)


class PollJobRow(Base):
    """A poll request for a namespace's ingest runner."""

    __tablename__ = "poll_job"
    __table_args__ = (
        CheckConstraint(
            "trigger IN ('api', 'cli', 'schedule')",
            name="ck_poll_job_trigger",
        ),
        CheckConstraint(
            "state IN ('pending', 'running', 'done', 'failed')",
            name="ck_poll_job_state",
        ),
        CheckConstraint(
            "(state = 'pending') = (started_at IS NULL)",
            name="ck_poll_job_started",
        ),
        CheckConstraint(
            "(state IN ('done', 'failed')) = (finished_at IS NOT NULL)",
            name="ck_poll_job_finished",
        ),
        Index(
            "uq_poll_job_pending",
            "namespace",
            "source_id",
            unique=True,
            postgresql_nulls_not_distinct=True,
            postgresql_where=text("state = 'pending'"),
        ),
        Index(
            "ix_poll_job_claim",
            "namespace",
            "requested_at",
            postgresql_where=text("state = 'pending'"),
        ),
        Index(
            "ix_poll_job_namespace_requested",
            "namespace",
            text("requested_at DESC"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=_UUID_DEFAULT
    )
    namespace: Mapped[str] = mapped_column(Text, nullable=False)
    source_id: Mapped[str | None] = mapped_column(Text)
    trigger: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by: Mapped[Any] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    state: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="pending"
    )
    requested_at: Mapped[datetime.datetime] = _now_column()
    started_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    finished_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    runner_id: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[Any] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    error: Mapped[Any] = mapped_column(JSONB(none_as_null=True), nullable=True)


class IngestRunnerRow(Base):
    """The ingest runner of one namespace, as it last reported itself."""

    __tablename__ = "ingest_runner"
    __table_args__ = (
        CheckConstraint(
            "state IN ('idle', 'polling', 'stopped')",
            name="ck_ingest_runner_state",
        ),
        CheckConstraint(
            "poll_interval_minutes >= 0",
            name="ck_ingest_runner_poll_interval_minutes",
        ),
    )

    namespace: Mapped[str] = mapped_column(Text, primary_key=True)
    instance_id: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[str] = mapped_column(Text, nullable=False)
    poll_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    heartbeat_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    stopped_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    state: Mapped[str] = mapped_column(Text, nullable=False)
    current_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    next_poll_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class AuthSessionRow(Base):
    """A server-side sign-in session (secrets Fernet-encrypted)."""

    __tablename__ = "auth_session"
    __table_args__ = (
        CheckConstraint("kind IN ('oidc', 'dev')", name="ck_auth_session_kind"),
        CheckConstraint(
            "idle_expires_at <= absolute_expires_at",
            name="ck_auth_session_idle_within_absolute",
        ),
        CheckConstraint(
            "(kind = 'oidc' AND access_token IS NOT NULL "
            "AND access_expires_at IS NOT NULL) OR (kind = 'dev' "
            "AND access_token IS NULL AND refresh_token IS NULL "
            "AND id_token IS NULL AND access_expires_at IS NULL)",
            name="ck_auth_session_tokens",
        ),
        Index("ix_auth_session_idle_expires_at", "idle_expires_at"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    claims: Mapped[str] = mapped_column(Text, nullable=False)
    access_token: Mapped[str | None] = mapped_column(Text)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    id_token: Mapped[str | None] = mapped_column(Text)
    access_expires_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_seen_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    idle_expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    absolute_expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class AuthLoginRow(Base):
    """A pending OIDC sign-in (single use, short-lived)."""

    __tablename__ = "auth_login"
    __table_args__ = (Index("ix_auth_login_expires_at", "expires_at"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
