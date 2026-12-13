"""
Initial catalog schema: tables, indexes and comments.

Hand-written and reviewed. An ADR is identified by its authored UUID
alone (``record.adr_uuid``), globally across registrations and
projects; source, project, path and ref are attributes. Beyond the
tables it creates what autogenerate cannot express: the partial unique
index ``uq_record_published_uuid`` (one published row per UUID, next to
the primary key ``(adr_uuid, kind, ref)``), the GIN index of
``record.search``, the partial expression index on
``(links ->> 'corrects')`` and ``COMMENT ON`` for the non-obvious
objects. The triggers follow in ``0002_triggers_and_search``.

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
        sa.PrimaryKeyConstraint("adr_uuid", "kind", "ref", name="pk_record"),
        _fk("record", "source_id", "source_registration.id"),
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
    op.create_index(
        "uq_record_published_uuid",
        "record",
        ["adr_uuid"],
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
            "adr_uuid", "digest", name="uq_decision_event_uuid_digest"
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
        _fk("not_indexed", "source_id", "source_registration.id"),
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


_COMMENTS: dict[str, str] = {
    "TABLE source_registration": (
        "Source registrations synced from catalog.yaml; never deleted, "
        "removed entries are disabled."
    ),
    "COLUMN source_registration.id": "Stable registration id from config.",
    "COLUMN source_registration.namespace": (
        "Namespace of the registration; fixed once stored, a move needs "
        "a new registration id."
    ),
    "COLUMN source_registration.type": "Source type: filesystem or gitlab.",
    "COLUMN source_registration.config": (
        "Type-specific registration settings; secrets excluded."
    ),
    "COLUMN source_registration.config_error": (
        "Why the registration is disabled because its config is invalid."
    ),
    "COLUMN source_registration.last_success_at": (
        "Start of the latest poll with status ok."
    ),
    "COLUMN source_registration.last_status": (
        "Latest poll outcome: never, ok, partial, failed or disabled."
    ),
    "TABLE revision": (
        "Immutable content-addressed snapshots for diffs, approval "
        "evidence and not-indexed documents."
    ),
    "COLUMN revision.digest": (
        "Versioned canonical content digest, e.g. sha256-v1:<hex>."
    ),
    "TABLE record": (
        "Indexed ADRs: one published row per UUID, candidates per UUID and ref."
    ),
    "COLUMN record.adr_uuid": (
        "Authored UUID: the identity of the ADR, unique across all "
        "sources and projects."
    ),
    "COLUMN record.kind": "Lifecycle state: published or candidate.",
    "COLUMN record.ref": (
        "Branch or ref the content was read from; keys a candidate."
    ),
    "COLUMN record.source_id": (
        "Registration the content comes from; an attribute that a move "
        "updates, like project and path."
    ),
    "COLUMN record.digest": "Digest of the current content.",
    "COLUMN record.previous_digest": (
        "Digest before the latest content change."
    ),
    "COLUMN record.change_token": (
        "Source change token used to skip unchanged files."
    ),
    "COLUMN record.metadata": "Parsed frontmatter as JSON.",
    "COLUMN record.title_source": (
        "Where the title came from: frontmatter, h1 or filename."
    ),
    "COLUMN record.decision_date_inferred": (
        "True when decision_date comes from the filename only."
    ),
    "COLUMN record.record_kind": "ADR kind: decision or erratum.",
    "COLUMN record.draft": "True for a draft: it cannot be decided yet.",
    "COLUMN record.links": "Validated outbound UUID links as JSON.",
    "COLUMN record.rendered_html": "Body rendered and sanitized at ingest.",
    "COLUMN record.erratum": (
        "Erratum content, NULL for decisions: JSON object {type "
        "(technical|editorial|null), section, reported_by, reported_date "
        "(YYYY-MM-DD), original_html, corrected_html, notes_html}; text "
        "values may be null, HTML is nh3-sanitized at ingest."
    ),
    "COLUMN record.issues": "Validation issues: severity, code, message.",
    "COLUMN record.author": "Push or commit author, if known.",
    "COLUMN record.search": "Trigger-maintained weighted full-text vector.",
    "COLUMN record.first_seen_at": (
        "When the ADR was first indexed; kept across moves."
    ),
    "COLUMN record.updated_at": "When the content digest last changed.",
    "COLUMN record.last_seen_at": "When ingest last wrote the row.",
    "INDEX uq_record_published_uuid": "One published row per ADR UUID.",
    "INDEX ix_record_location": (
        "Change-token lookups of a listing, which knows paths only."
    ),
    "INDEX ix_record_links_corrects": (
        "Reverse lookup of the errata that correct one decision UUID."
    ),
    "TABLE decision_event": (
        "Append-only formal decisions, one per ADR UUID and digest."
    ),
    "COLUMN decision_event.digest": "Digest of the decided content.",
    "COLUMN decision_event.action": "Decision: accepted or rejected.",
    "COLUMN decision_event.actor_issuer": "Reviewer token issuer.",
    "COLUMN decision_event.actor_subject": "Reviewer token subject.",
    "COLUMN decision_event.policy_id": "Approval policy id applied.",
    "COLUMN decision_event.policy_version": (
        "Approval policy version applied."
    ),
    "COLUMN decision_event.provenance": (
        "Historical snapshot of the decided row: kind, source, project, "
        "ref, path and source URL at decision time."
    ),
    "TABLE not_indexed": (
        "Documents intake found but could not index (dead-letter list), "
        "keyed by location; entries are only cleared automatically."
    ),
    "COLUMN not_indexed.origin": "Intake that found it: poll or push.",
    "COLUMN not_indexed.reasons": (
        "Why it is not indexed: list of {severity, code, message}."
    ),
    "COLUMN not_indexed.digest": (
        "Digest of the content as found; NULL when it could not be read."
    ),
    "COLUMN not_indexed.holder_uuid": (
        "For a losing duplicate: the UUID it claims, held by another file."
    ),
    "COLUMN not_indexed.change_token": (
        "Source change token used to skip unchanged files; NULL forces a "
        "re-read on every poll."
    ),
    "COLUMN not_indexed.last_seen_at": "When intake last wrote the entry.",
    "TABLE intake_run": "Log of poll and push intake runs.",
    "COLUMN intake_run.source_id": (
        "Registration id as requested; not a foreign key so rejected "
        "pushes to unknown ids are logged too."
    ),
    "COLUMN intake_run.identity": "Who triggered the run; no secrets.",
    "COLUMN intake_run.delivery_id": (
        "Client-supplied push delivery id for deduplication."
    ),
    "COLUMN intake_run.status": "running, ok, partial or failed.",
    "COLUMN intake_run.counts": "Outcome counters of the run.",
    "TABLE auth_session": (
        "Server-side sign-in sessions (BFF); the browser holds only the "
        "opaque cookie value."
    ),
    "COLUMN auth_session.id": (
        "Hex SHA-256 of the session cookie value; never the raw value."
    ),
    "COLUMN auth_session.kind": (
        "oidc (IdP sign-in) or dev (dev login, accepted only while dev "
        "auth is enabled)."
    ),
    "COLUMN auth_session.claims": (
        "Fernet token (ADRIANO_SESSION_KEY) of the validated access-token "
        "claims as JSON."
    ),
    "COLUMN auth_session.access_token": (
        "Fernet token of the IdP access token; NULL for dev sessions."
    ),
    "COLUMN auth_session.refresh_token": (
        "Fernet token of the current (rotated) refresh token; NULL for "
        "dev sessions or without one."
    ),
    "COLUMN auth_session.id_token": (
        "Fernet token of the ID token (id_token_hint at logout); NULL for "
        "dev sessions."
    ),
    "COLUMN auth_session.idle_expires_at": (
        "Sliding expiry, extended by activity; never after absolute_expires_at."
    ),
    "COLUMN auth_session.absolute_expires_at": (
        "Hard end of the session (sign-in time + ADRIANO_SESSION_MAX_HOURS)."
    ),
    "TABLE auth_login": (
        "Pending OIDC sign-ins; a row is deleted when its callback "
        "consumes it (single-use state)."
    ),
    "COLUMN auth_login.id": "Hex SHA-256 of the sign-in state.",
    "COLUMN auth_login.payload": (
        "Fernet token of the PKCE verifier, nonce, return path and "
        "redirect URI as JSON."
    ),
}


def upgrade() -> None:
    """Create the catalog schema."""
    _create_source_registration()
    _create_revision()
    _create_record()
    _create_decision_event()
    _create_not_indexed()
    _create_intake_run()
    _create_auth_tables()
    for target, text in _COMMENTS.items():
        # Static constants of this migration; quotes escaped anyway.
        escaped = text.replace("'", "''")
        op.execute(f"COMMENT ON {target} IS '{escaped}'")


def downgrade() -> None:
    """Drop the catalog schema."""
    for table in (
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
