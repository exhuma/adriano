"""
Initial catalog schema: tables, keys and indexes.

Hand-written and reviewed. An ADR is identified by its namespace and
authored UUID (``record.namespace``, ``record.adr_uuid``); source,
project, path and ref are attributes. Rows reference their registration
by ``(id, namespace)``, so a row's namespace is its registration's.
Beyond the tables it creates what autogenerate cannot express: the
partial unique index ``uq_record_published_uuid`` (one published row
per namespace and UUID, next to the primary key ``(namespace, adr_uuid,
kind, ref)``), the GIN index of ``record.search`` and the partial
expression index on ``(links ->> 'corrects')``. The ingest runners'
tables ``poll_job`` (the poll requests, deduplicated per namespace and
source by the partial unique index ``uq_poll_job_pending``, ``NULLS NOT
DISTINCT`` so a whole-namespace request counts once) and
``ingest_runner`` (one row per namespace runner) have no foreign keys,
like ``intake_run``. The triggers and the ``COMMENT ON`` documentation
of the non-obvious objects follow in ``0002_triggers_and_search``.

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID

from alembic import op

revision: str = "0001_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UUID_DEFAULT = sa.text("gen_random_uuid()")


def _now(name: str) -> sa.Column:
    """
    Build a non-null ``timestamptz`` column defaulting to ``now()``.

    :param name: Column name.
    :returns: The column.
    """
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now(),
        nullable=False,
    )


def _ts(name: str, nullable: bool = False) -> sa.Column:
    """
    Build a ``timestamptz`` column without a default.

    :param name: Column name.
    :param nullable: Whether NULL is allowed.
    :returns: The column.
    """
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    """
    Build a named single-column foreign key.

    :param table: Local table (for the constraint name).
    :param column: Local column.
    :param target: ``table.column`` referenced.
    :returns: The constraint ``fk_<table>_<column>``.
    """
    return sa.ForeignKeyConstraint(
        [column], [target], name=f"fk_{table}_{column}"
    )


def _registration_fk(table: str) -> sa.ForeignKeyConstraint:
    """
    Build the foreign key ``(source_id, namespace)`` to a registration.

    :param table: Local table (for the constraint name).
    :returns: The constraint ``fk_<table>_registration``.
    """
    return sa.ForeignKeyConstraint(
        ["source_id", "namespace"],
        ["source_registration.id", "source_registration.namespace"],
        name=f"fk_{table}_registration",
    )


def _create_source_registration() -> None:
    op.create_table(
        "source_registration",
        sa.Column("id", sa.Text),
        sa.Column("namespace", sa.Text, nullable=False),
        sa.Column("type", sa.Text, nullable=False),
        sa.Column("config", JSONB, nullable=False),
        sa.Column("enabled", sa.Boolean, nullable=False),
        sa.Column("config_error", sa.Text),
        _ts("last_attempt_at", nullable=True),
        _ts("last_success_at", nullable=True),
        sa.Column(
            "last_status", sa.Text, nullable=False, server_default="never"
        ),
        sa.Column("last_error", JSONB),
        sa.CheckConstraint(
            "last_status IN ('never', 'ok', 'partial', 'failed', 'disabled')",
            name="ck_source_registration_last_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_source_registration"),
        sa.UniqueConstraint(
            "id", "namespace", name="uq_source_registration_id_namespace"
        ),
    )


def _create_revision() -> None:
    op.create_table(
        "revision",
        sa.Column("digest", sa.Text),
        sa.Column("content", sa.Text, nullable=False),
        _now("created_at"),
        sa.PrimaryKeyConstraint("digest", name="pk_revision"),
    )


def _create_record() -> None:
    op.create_table(
        "record",
        sa.Column("namespace", sa.Text, nullable=False),
        sa.Column("adr_uuid", UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("ref", sa.Text, nullable=False),
        sa.Column("source_id", sa.Text, nullable=False),
        sa.Column("project", sa.Text, nullable=False),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("digest", sa.Text, nullable=False),
        sa.Column("previous_digest", sa.Text),
        sa.Column("change_token", sa.Text),
        sa.Column("metadata", JSONB, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("title_source", sa.Text, nullable=False),
        sa.Column("decision_date", sa.Date),
        sa.Column("decision_date_inferred", sa.Boolean, nullable=False),
        sa.Column("record_kind", sa.Text, nullable=False),
        sa.Column("draft", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("links", JSONB, nullable=False),
        sa.Column("rendered_html", sa.Text, nullable=False),
        sa.Column("erratum", JSONB),
        sa.Column("issues", JSONB, nullable=False),
        sa.Column("source_url", sa.Text),
        sa.Column("author", sa.Text),
        sa.Column("search", TSVECTOR, nullable=False),
        _now("first_seen_at"),
        _now("updated_at"),
        _now("last_seen_at"),
        sa.PrimaryKeyConstraint(
            "namespace", "adr_uuid", "kind", "ref", name="pk_record"
        ),
        _registration_fk("record"),
        _fk("record", "digest", "revision.digest"),
        _fk("record", "previous_digest", "revision.digest"),
        sa.CheckConstraint(
            "kind IN ('published', 'candidate')", name="ck_record_kind"
        ),
        sa.CheckConstraint(
            "title_source IN ('frontmatter', 'h1', 'filename')",
            name="ck_record_title_source",
        ),
        sa.CheckConstraint(
            "record_kind IN ('decision', 'erratum')",
            name="ck_record_record_kind",
        ),
    )
    _create_record_indexes()


def _create_record_indexes() -> None:
    op.create_index(
        "uq_record_published_uuid",
        "record",
        ["namespace", "adr_uuid"],
        unique=True,
        postgresql_where=sa.text("kind = 'published'"),
    )
    op.create_index(
        "ix_record_location", "record", ["source_id", "project", "path"]
    )
    op.create_index(
        "ix_record_search", "record", ["search"], postgresql_using="gin"
    )
    op.execute(
        "CREATE INDEX ix_record_links_corrects ON record "
        "((links ->> 'corrects')) WHERE (links ->> 'corrects') IS NOT NULL"
    )


def _create_decision_event() -> None:
    op.create_table(
        "decision_event",
        sa.Column("id", UUID(as_uuid=True), server_default=_UUID_DEFAULT),
        sa.Column("namespace", sa.Text, nullable=False),
        sa.Column("adr_uuid", UUID(as_uuid=True), nullable=False),
        sa.Column("digest", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("actor_issuer", sa.Text, nullable=False),
        sa.Column("actor_subject", sa.Text, nullable=False),
        sa.Column("actor_display", sa.Text),
        sa.Column("actor_email", sa.Text),
        sa.Column("comment", sa.Text),
        sa.Column("policy_id", sa.Text, nullable=False),
        sa.Column("policy_version", sa.Integer, nullable=False),
        sa.Column("provenance", JSONB, nullable=False),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_decision_event"),
        _fk("decision_event", "digest", "revision.digest"),
        sa.UniqueConstraint(
            "namespace",
            "adr_uuid",
            "digest",
            name="uq_decision_event_ns_uuid_digest",
        ),
        sa.CheckConstraint(
            "action IN ('accepted', 'rejected')",
            name="ck_decision_event_action",
        ),
    )


def _create_not_indexed() -> None:
    op.create_table(
        "not_indexed",
        sa.Column("source_id", sa.Text, nullable=False),
        sa.Column("namespace", sa.Text, nullable=False),
        sa.Column("project", sa.Text, nullable=False),
        sa.Column("path", sa.Text, nullable=False),
        sa.Column("ref", sa.Text, nullable=False),
        sa.Column("origin", sa.Text, nullable=False),
        sa.Column("reasons", JSONB, nullable=False),
        sa.Column("digest", sa.Text),
        sa.Column("holder_uuid", UUID(as_uuid=True)),
        sa.Column("change_token", sa.Text),
        sa.Column("source_url", sa.Text),
        _now("first_seen_at"),
        _now("last_seen_at"),
        sa.PrimaryKeyConstraint(
            "source_id", "project", "path", "ref", name="pk_not_indexed"
        ),
        _registration_fk("not_indexed"),
        _fk("not_indexed", "digest", "revision.digest"),
        sa.CheckConstraint(
            "origin IN ('poll', 'push')", name="ck_not_indexed_origin"
        ),
    )


def _create_intake_run() -> None:
    op.create_table(
        "intake_run",
        sa.Column("id", UUID(as_uuid=True), server_default=_UUID_DEFAULT),
        sa.Column("source_id", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("identity", JSONB),
        sa.Column("delivery_id", sa.Text),
        _now("started_at"),
        _ts("finished_at", nullable=True),
        sa.Column("status", sa.Text, nullable=False),
        sa.Column("counts", JSONB),
        sa.Column("errors", JSONB),
        sa.PrimaryKeyConstraint("id", name="pk_intake_run"),
        sa.CheckConstraint(
            "kind IN ('poll', 'push')", name="ck_intake_run_kind"
        ),
        sa.CheckConstraint(
            "status IN ('running', 'ok', 'partial', 'failed')",
            name="ck_intake_run_status",
        ),
    )
    op.create_index(
        "uq_intake_run_delivery",
        "intake_run",
        ["source_id", "delivery_id"],
        unique=True,
        postgresql_where=sa.text("delivery_id IS NOT NULL"),
    )


def _create_auth_tables() -> None:
    op.create_table(
        "auth_session",
        sa.Column("id", sa.Text),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("subject", sa.Text, nullable=False),
        sa.Column("claims", sa.Text, nullable=False),
        sa.Column("access_token", sa.Text),
        sa.Column("refresh_token", sa.Text),
        sa.Column("id_token", sa.Text),
        _ts("access_expires_at", nullable=True),
        _ts("created_at"),
        _ts("last_seen_at"),
        _ts("idle_expires_at"),
        _ts("absolute_expires_at"),
        sa.PrimaryKeyConstraint("id", name="pk_auth_session"),
        sa.CheckConstraint(
            "kind IN ('oidc', 'dev')", name="ck_auth_session_kind"
        ),
        sa.CheckConstraint(
            "idle_expires_at <= absolute_expires_at",
            name="ck_auth_session_idle_within_absolute",
        ),
        sa.CheckConstraint(
            "(kind = 'oidc' AND access_token IS NOT NULL "
            "AND access_expires_at IS NOT NULL) OR (kind = 'dev' "
            "AND access_token IS NULL AND refresh_token IS NULL "
            "AND id_token IS NULL AND access_expires_at IS NULL)",
            name="ck_auth_session_tokens",
        ),
    )
    op.create_index(
        "ix_auth_session_idle_expires_at", "auth_session", ["idle_expires_at"]
    )
    op.create_table(
        "auth_login",
        sa.Column("id", sa.Text),
        sa.Column("payload", sa.Text, nullable=False),
        _ts("expires_at"),
        sa.PrimaryKeyConstraint("id", name="pk_auth_login"),
    )
    op.create_index("ix_auth_login_expires_at", "auth_login", ["expires_at"])


def _create_poll_job() -> None:
    op.create_table(
        "poll_job",
        sa.Column("id", UUID(as_uuid=True), server_default=_UUID_DEFAULT),
        sa.Column("namespace", sa.Text, nullable=False),
        sa.Column("source_id", sa.Text),
        sa.Column("trigger", sa.Text, nullable=False),
        sa.Column("requested_by", JSONB),
        sa.Column("state", sa.Text, nullable=False, server_default="pending"),
        _now("requested_at"),
        _ts("started_at", nullable=True),
        _ts("finished_at", nullable=True),
        sa.Column("runner_id", sa.Text),
        sa.Column("outcome", JSONB),
        sa.Column("error", JSONB),
        sa.PrimaryKeyConstraint("id", name="pk_poll_job"),
        sa.CheckConstraint(
            "trigger IN ('api', 'cli', 'schedule')",
            name="ck_poll_job_trigger",
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'running', 'done', 'failed')",
            name="ck_poll_job_state",
        ),
        sa.CheckConstraint(
            "(state = 'pending') = (started_at IS NULL)",
            name="ck_poll_job_started",
        ),
        sa.CheckConstraint(
            "(state IN ('done', 'failed')) = (finished_at IS NOT NULL)",
            name="ck_poll_job_finished",
        ),
    )
    op.create_index(
        "uq_poll_job_pending",
        "poll_job",
        ["namespace", "source_id"],
        unique=True,
        postgresql_nulls_not_distinct=True,
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.create_index(
        "ix_poll_job_claim",
        "poll_job",
        ["namespace", "requested_at"],
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.execute(
        "CREATE INDEX ix_poll_job_namespace_requested ON poll_job "
        "(namespace, requested_at DESC)"
    )


def _create_ingest_runner() -> None:
    op.create_table(
        "ingest_runner",
        sa.Column("namespace", sa.Text),
        sa.Column("instance_id", sa.Text, nullable=False),
        sa.Column("version", sa.Text, nullable=False),
        sa.Column("poll_interval_minutes", sa.Integer, nullable=False),
        _ts("started_at"),
        _ts("heartbeat_at"),
        _ts("stopped_at", nullable=True),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("current_job_id", UUID(as_uuid=True)),
        _ts("next_poll_at", nullable=True),
        sa.PrimaryKeyConstraint("namespace", name="pk_ingest_runner"),
        sa.CheckConstraint(
            "state IN ('idle', 'polling', 'stopped')",
            name="ck_ingest_runner_state",
        ),
        sa.CheckConstraint(
            "poll_interval_minutes >= 0",
            name="ck_ingest_runner_poll_interval_minutes",
        ),
    )


def upgrade() -> None:
    """Create the catalog schema."""
    _create_source_registration()
    _create_revision()
    _create_record()
    _create_decision_event()
    _create_not_indexed()
    _create_intake_run()
    _create_auth_tables()
    _create_poll_job()
    _create_ingest_runner()


def downgrade() -> None:
    """Drop the catalog schema."""
    for table in (
        "ingest_runner",
        "poll_job",
        "auth_login",
        "auth_session",
        "intake_run",
        "not_indexed",
        "decision_event",
        "record",
        "revision",
        "source_registration",
    ):
        op.drop_table(table)
