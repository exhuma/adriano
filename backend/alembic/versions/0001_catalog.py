"""
The whole catalog schema: tables, indexes, triggers and comments.

Hand-written and reviewed. An ADR is identified by its space and
authored UUID (``record.space``, ``record.adr_uuid``); source,
project, path and ref are attributes.

Spaces, members, sources and runners are tables of the ``purveyor``
library, those of the sign-in belong to ``turnstile``; each library
creates its own, before this migration runs. Foreign keys refer to them:

- Whatever comes from a source goes with the source, and with its space:
  records, not-indexed entries, push tokens and push deliveries.
  ``record.space`` and ``not_indexed.space`` repeat the short name of the
  source's space for the queries. They have no foreign key of their own:
  a sync would lock the space with every row while the removal of a
  source holds that lock, and both would wait for each other.
- ``decision_event`` refers to the space only. Decisions outlive their
  source, and a space with decisions can't be deleted.

Beyond the tables it creates what autogenerate cannot express:

- the partial unique index ``uq_record_published_uuid`` (one published
  row per space and UUID, next to the primary key ``(space,
  adr_uuid, kind, ref)``), the GIN index of ``record.search`` and the
  partial expression index on ``(links ->> 'corrects')``;
- the trigger-maintained weighted ``record.search`` tsvector (title A;
  UUID/project/path B, the path also split at ``/`` and ``.`` so file
  name parts match; body C with the ``simple`` configuration so code
  identifiers and UUIDs stay searchable; body D with ``english`` for
  stemmed matches). A trigger is used instead of a generated column
  because the body lives in ``revision``;
- the append-only statement triggers on ``decision_event``: UPDATE,
  DELETE and TRUNCATE (also one cascading from another table) are
  refused. The table owner (and any superuser) can still disable or
  drop the triggers; see docs/operator/backup-restore.rst for running
  the app with a non-owner role;
- ``COMMENT ON`` for the non-obvious objects (``_COMMENTS``).

shortcut: longer than 500 lines, because a baseline is one listing of
the schema; a later change of the schema is a migration of its own.

Revision ID: 0001_catalog
Revises:
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID

from alembic import op

revision: str = "0001_catalog"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UUID_DEFAULT = sa.text("gen_random_uuid()")

_SEARCH_FUNCTION = """
CREATE FUNCTION record_search_vector() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    body text;
BEGIN
    SELECT r.content INTO body FROM revision AS r
    WHERE r.digest = NEW.digest;
    NEW.search :=
        setweight(to_tsvector('simple', coalesce(NEW.title, '')), 'A')
        || setweight(to_tsvector('simple', concat_ws(' ',
            NEW.adr_uuid::text, NEW.project, NEW.path,
            translate(NEW.path, '/.', '  '))), 'B')
        || setweight(to_tsvector('simple', coalesce(body, '')), 'C')
        || setweight(to_tsvector('english', coalesce(body, '')), 'D');
    RETURN NEW;
END;
$$
"""

_SEARCH_TRIGGER = """
CREATE TRIGGER record_search_vector
BEFORE INSERT OR UPDATE OF title, adr_uuid, project, path, digest
ON record
FOR EACH ROW EXECUTE FUNCTION record_search_vector()
"""

_APPEND_ONLY_FUNCTION = """
CREATE FUNCTION decision_event_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'decision_event is append-only: % is not allowed',
        TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$
"""

# Statement level so that even an UPDATE/DELETE matching no rows fails.
# TRUNCATE bypasses UPDATE/DELETE triggers, hence its own trigger.
_APPEND_ONLY_TRIGGERS = (
    "CREATE TRIGGER decision_event_append_only "
    "BEFORE UPDATE OR DELETE ON decision_event "
    "FOR EACH STATEMENT EXECUTE FUNCTION decision_event_append_only()",
    "CREATE TRIGGER decision_event_no_truncate "
    "BEFORE TRUNCATE ON decision_event "
    "FOR EACH STATEMENT EXECUTE FUNCTION decision_event_append_only()",
)


#: ``COMMENT ON`` text per object.
_COMMENTS: dict[str, str] = {
    "TABLE space_settings": (
        "What the managers of a space decide about reading and approval. A "
        "space without a row has the defaults."
    ),
    "COLUMN space_settings.visibility": (
        "Who reads besides the people of the space: members (nobody), "
        "signed_in (everyone signed in, fully) or public (everyone, the "
        "published records and outcomes)."
    ),
    "COLUMN space_settings.allow_self_approval": (
        "True when authors may decide their own records."
    ),
    "TABLE revision": (
        "Immutable content-addressed snapshots for diffs, approval evidence and"
        " not-indexed documents."
    ),
    "COLUMN revision.digest": (
        "Versioned canonical content digest, e.g. sha256-v1:<hex>."
    ),
    "TABLE record": (
        "Indexed ADRs: one published row per space and UUID, candidates per"
        " space, UUID and ref."
    ),
    "COLUMN record.space": (
        "Short name of the space, always its source's; part of the identity."
    ),
    "COLUMN record.adr_uuid": (
        "Authored UUID; with the space the identity of the ADR."
    ),
    "COLUMN record.kind": "Lifecycle state: published or candidate.",
    "COLUMN record.ref": (
        "Branch the content was pushed from; keys a candidate. Published "
        "content has the branch of its source, or HEAD for the default one."
    ),
    "COLUMN record.source_id": (
        "Source the content comes from; an attribute that a move updates, like "
        "project and path."
    ),
    "COLUMN record.digest": "Digest of the current content.",
    "COLUMN record.previous_digest": "Digest before the latest content change.",
    "COLUMN record.change_token": (
        "Hash of the file as last synced; an equal file is skipped."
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
    "COLUMN record.links": (
        "Validated outbound links as JSON; targets as space:uuid."
    ),
    "COLUMN record.rendered_html": "Body rendered and sanitized at ingest.",
    "COLUMN record.erratum": (
        "Erratum content, NULL for decisions: JSON object {type "
        "(technical|editorial|null), section, reported_by, reported_date (YYYY-"
        "MM-DD), original_html, corrected_html, notes_html}; text values may be"
        " null, HTML is nh3-sanitized at ingest."
    ),
    "COLUMN record.issues": "Validation issues: severity, code, message.",
    "COLUMN record.author": "Push or commit author, if known.",
    "COLUMN record.search": "Trigger-maintained weighted full-text vector.",
    "COLUMN record.first_seen_at": (
        "When the ADR was first indexed; kept across moves."
    ),
    "COLUMN record.updated_at": "When the content digest last changed.",
    "COLUMN record.last_seen_at": "When ingest last wrote the row.",
    "INDEX uq_record_published_uuid": "One published row per ADR.",
    "INDEX ix_record_location": (
        "Change-token lookups of a listing, which knows paths only."
    ),
    "INDEX ix_record_links_corrects": (
        "Reverse lookup of the errata that correct one decision."
    ),
    "TABLE decision_event": (
        "Append-only formal decisions, one per ADR and digest."
    ),
    "COLUMN decision_event.space": "Space of the decided ADR.",
    "COLUMN decision_event.digest": "Digest of the decided content.",
    "COLUMN decision_event.action": "Decision: accepted or rejected.",
    "COLUMN decision_event.actor_id": (
        "Id of the reviewer, as turnstile_account.id; not a foreign key, so "
        "the history outlives the account."
    ),
    "COLUMN decision_event.provenance": (
        "Historical snapshot of the decided row: kind, source, project, ref, "
        "path and source URL at decision time."
    ),
    "TABLE not_indexed": (
        "Documents intake found but could not index (dead-letter list), keyed "
        "by location; entries are only cleared automatically."
    ),
    "COLUMN not_indexed.origin": "What found it: sync or push.",
    "COLUMN not_indexed.reasons": (
        "Why it is not indexed: list of {severity, code, message}."
    ),
    "COLUMN not_indexed.digest": (
        "Digest of the content as found; NULL when it could not be stored."
    ),
    "COLUMN not_indexed.space": "Short name of the source's space.",
    "COLUMN not_indexed.holder_uuid": (
        "For a losing duplicate: the UUID it claims, held by another file of "
        "the same space."
    ),
    "COLUMN not_indexed.change_token": (
        "Hash of the file as last synced; an equal file is skipped. NULL "
        "looks at it again with every sync."
    ),
    "COLUMN not_indexed.last_seen_at": "When intake last wrote the entry.",
    "TABLE push_token": "Tokens a CI job pushes candidates to one source with.",
    "COLUMN push_token.token_hash": (
        "SHA-256 of the token, which is not stored."
    ),
    "COLUMN push_token.created_by": (
        "Id of the manager who made it, as turnstile_account.id."
    ),
    "TABLE push_delivery": (
        "Accepted pushes that named a delivery id, so a repeated one gets the "
        "first answer."
    ),
    "COLUMN push_delivery.result": "The answer to the push.",
}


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


def _fk(
    table: str, column: str, target: str, ondelete: str | None = None
) -> sa.ForeignKeyConstraint:
    """
    Build a named single-column foreign key.

    :param table: Local table (for the constraint name).
    :param column: Local column.
    :param target: ``table.column`` referenced.
    :param ondelete: What happens to the row with its target.
    :returns: The constraint ``fk_<table>_<column>``.
    """
    return sa.ForeignKeyConstraint(
        [column], [target], name=f"fk_{table}_{column}", ondelete=ondelete
    )


def _source_fk(table: str) -> sa.ForeignKeyConstraint:
    """
    Build the foreign key of rows that go with their source.

    :param table: Local table (for the constraint name).
    :returns: The constraint ``fk_<table>_source_id``.
    """
    return _fk(table, "source_id", "purveyor_source.id", "CASCADE")


def _create_space_settings() -> None:
    op.create_table(
        "space_settings",
        sa.Column("space_id", UUID(as_uuid=True)),
        sa.Column("visibility", sa.Text, nullable=False),
        sa.Column("approval_required", sa.Boolean, nullable=False),
        sa.Column("allow_self_approval", sa.Boolean, nullable=False),
        sa.PrimaryKeyConstraint("space_id", name="pk_space_settings"),
        _fk("space_settings", "space_id", "purveyor_space.id", "CASCADE"),
        sa.CheckConstraint(
            "visibility IN ('members', 'signed_in', 'public')",
            name="ck_space_settings_visibility",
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
        sa.Column("space", sa.Text, nullable=False),
        sa.Column("adr_uuid", UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("ref", sa.Text, nullable=False),
        sa.Column("source_id", UUID(as_uuid=True), nullable=False),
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
            "space", "adr_uuid", "kind", "ref", name="pk_record"
        ),
        _source_fk("record"),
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
        ["space", "adr_uuid"],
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
        sa.Column("space", sa.Text, nullable=False),
        sa.Column("adr_uuid", UUID(as_uuid=True), nullable=False),
        sa.Column("digest", sa.Text, nullable=False),
        sa.Column("action", sa.Text, nullable=False),
        sa.Column("actor_id", sa.Text, nullable=False),
        sa.Column("actor_display", sa.Text),
        sa.Column("actor_email", sa.Text),
        sa.Column("comment", sa.Text),
        sa.Column("provenance", JSONB, nullable=False),
        _now("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_decision_event"),
        _fk("decision_event", "digest", "revision.digest"),
        _fk("decision_event", "space", "purveyor_space.slug", "RESTRICT"),
        sa.UniqueConstraint(
            "space",
            "adr_uuid",
            "digest",
            name="uq_decision_event_space_uuid_digest",
        ),
        sa.CheckConstraint(
            "action IN ('accepted', 'rejected')",
            name="ck_decision_event_action",
        ),
    )


def _create_not_indexed() -> None:
    op.create_table(
        "not_indexed",
        sa.Column("source_id", UUID(as_uuid=True), nullable=False),
        sa.Column("space", sa.Text, nullable=False),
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
        _source_fk("not_indexed"),
        _fk("not_indexed", "digest", "revision.digest"),
        sa.CheckConstraint(
            "origin IN ('sync', 'push')", name="ck_not_indexed_origin"
        ),
    )


def _create_push_token() -> None:
    op.create_table(
        "push_token",
        sa.Column("id", UUID(as_uuid=True), server_default=_UUID_DEFAULT),
        sa.Column("source_id", UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("token_hash", sa.Text, nullable=False),
        sa.Column("created_by", sa.Text, nullable=False),
        _now("created_at"),
        _ts("last_used_at", nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_push_token"),
        _source_fk("push_token"),
        sa.UniqueConstraint("token_hash", name="uq_push_token_token_hash"),
    )
    op.create_index("ix_push_token_source_id", "push_token", ["source_id"])


def _create_push_delivery() -> None:
    op.create_table(
        "push_delivery",
        sa.Column("source_id", UUID(as_uuid=True), nullable=False),
        sa.Column("delivery_id", sa.Text, nullable=False),
        sa.Column("result", JSONB, nullable=False),
        _now("received_at"),
        sa.PrimaryKeyConstraint(
            "source_id", "delivery_id", name="pk_push_delivery"
        ),
        _source_fk("push_delivery"),
    )


def _create_triggers() -> None:
    op.execute(_SEARCH_FUNCTION)
    op.execute(_SEARCH_TRIGGER)
    op.execute(_APPEND_ONLY_FUNCTION)
    for trigger in _APPEND_ONLY_TRIGGERS:
        op.execute(trigger)
    op.execute(
        "COMMENT ON TRIGGER decision_event_no_truncate ON decision_event "
        "IS 'Refuses TRUNCATE: decision history is append-only.'"
    )


def _create_comments() -> None:
    for target, text in _COMMENTS.items():
        # Static constants of this migration; quotes escaped anyway.
        escaped = text.replace("'", "''")
        op.execute(f"COMMENT ON {target} IS '{escaped}'")


def upgrade() -> None:
    """Create the catalog schema."""
    _create_space_settings()
    _create_revision()
    _create_record()
    _create_decision_event()
    _create_not_indexed()
    _create_push_token()
    _create_push_delivery()
    _create_triggers()
    _create_comments()


def downgrade() -> None:
    """Drop the catalog schema."""
    for table in (
        "push_delivery",
        "push_token",
        "not_indexed",
        "decision_event",
        "record",
        "revision",
        "space_settings",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION decision_event_append_only()")
    op.execute("DROP FUNCTION record_search_vector()")
