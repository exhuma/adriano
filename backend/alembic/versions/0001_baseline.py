"""
The whole catalog schema: tables, indexes, triggers and comments.

Hand-written and reviewed. An ADR is identified by its namespace and
authored UUID (``record.namespace``, ``record.adr_uuid``); source,
project, path and ref are attributes. Rows reference their registration
by ``(id, namespace)``, so a row's namespace is its registration's.
Beyond the tables it creates what autogenerate cannot express:

- the partial unique index ``uq_record_published_uuid`` (one published
  row per namespace and UUID, next to the primary key ``(namespace,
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

The ingest runners' tables ``poll_job`` (the poll requests, deduplicated
per namespace and source by the partial unique index
``uq_poll_job_pending``, ``NULLS NOT DISTINCT`` so a whole-namespace
request counts once) and ``ingest_runner`` (one row per namespace
runner) have no foreign keys, like ``intake_run``.

shortcut: longer than 500 lines, because a baseline is one listing of
the schema; a later change of the schema is a migration of its own.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID

from alembic import op

revision: str = "0001_baseline"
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
    "TABLE source_registration": (
        "Source registrations synced from catalog.yaml; never deleted, removed "
        "entries are disabled."
    ),
    "COLUMN source_registration.id": "Stable registration id from config.",
    "COLUMN source_registration.namespace": (
        "Namespace of the registration; fixed once stored, a move needs a new "
        "registration id."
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
        "Immutable content-addressed snapshots for diffs, approval evidence and"
        " not-indexed documents."
    ),
    "COLUMN revision.digest": (
        "Versioned canonical content digest, e.g. sha256-v1:<hex>."
    ),
    "TABLE record": (
        "Indexed ADRs: one published row per namespace and UUID, candidates per"
        " namespace, UUID and ref."
    ),
    "COLUMN record.namespace": (
        "Namespace of the ADR, always its registration's; part of the identity."
    ),
    "COLUMN record.adr_uuid": (
        "Authored UUID; with the namespace the identity of the ADR."
    ),
    "COLUMN record.kind": "Lifecycle state: published or candidate.",
    "COLUMN record.ref": (
        "Branch or ref the content was read from; keys a candidate."
    ),
    "COLUMN record.source_id": (
        "Registration the content comes from; an attribute that a move updates,"
        " like project and path."
    ),
    "COLUMN record.digest": "Digest of the current content.",
    "COLUMN record.previous_digest": "Digest before the latest content change.",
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
    "COLUMN record.links": (
        "Validated outbound links as JSON; targets as namespace:uuid."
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
    "COLUMN decision_event.namespace": "Namespace of the decided ADR.",
    "COLUMN decision_event.digest": "Digest of the decided content.",
    "COLUMN decision_event.action": "Decision: accepted or rejected.",
    "COLUMN decision_event.actor_issuer": "Reviewer token issuer.",
    "COLUMN decision_event.actor_subject": "Reviewer token subject.",
    "COLUMN decision_event.policy_id": "Approval policy id applied.",
    "COLUMN decision_event.policy_version": "Approval policy version applied.",
    "COLUMN decision_event.provenance": (
        "Historical snapshot of the decided row: kind, source, project, ref, "
        "path and source URL at decision time."
    ),
    "TABLE not_indexed": (
        "Documents intake found but could not index (dead-letter list), keyed "
        "by location; entries are only cleared automatically."
    ),
    "COLUMN not_indexed.origin": "Intake that found it: poll or push.",
    "COLUMN not_indexed.reasons": (
        "Why it is not indexed: list of {severity, code, message}."
    ),
    "COLUMN not_indexed.digest": (
        "Digest of the content as found; NULL when it could not be read."
    ),
    "COLUMN not_indexed.namespace": "Namespace of the registration.",
    "COLUMN not_indexed.holder_uuid": (
        "For a losing duplicate: the UUID it claims, held by another file of "
        "the same namespace."
    ),
    "COLUMN not_indexed.change_token": (
        "Source change token used to skip unchanged files; NULL forces a re-"
        "read on every poll."
    ),
    "COLUMN not_indexed.last_seen_at": "When intake last wrote the entry.",
    "TABLE intake_run": "Log of poll and push intake runs.",
    "COLUMN intake_run.source_id": (
        "Registration id as requested; not a foreign key so rejected pushes to "
        "unknown ids are logged too."
    ),
    "COLUMN intake_run.identity": "Who triggered the run; no secrets.",
    "COLUMN intake_run.delivery_id": (
        "Client-supplied push delivery id for deduplication."
    ),
    "COLUMN intake_run.status": "running, ok, partial or failed.",
    "COLUMN intake_run.counts": "Outcome counters of the run.",
    "TABLE auth_session": (
        "Server-side sign-in sessions (BFF); the browser holds only the opaque "
        "cookie value."
    ),
    "COLUMN auth_session.id": (
        "Hex SHA-256 of the session cookie value; never the raw value."
    ),
    "COLUMN auth_session.kind": (
        "oidc (IdP sign-in) or dev (dev login, accepted only while dev auth is "
        "enabled)."
    ),
    "COLUMN auth_session.claims": (
        "Fernet token (ADRIANO_SESSION_KEY) of the validated access-token "
        "claims as JSON."
    ),
    "COLUMN auth_session.access_token": (
        "Fernet token of the IdP access token; NULL for dev sessions."
    ),
    "COLUMN auth_session.refresh_token": (
        "Fernet token of the current (rotated) refresh token; NULL for dev "
        "sessions or without one."
    ),
    "COLUMN auth_session.id_token": (
        "Fernet token of the ID token (id_token_hint at logout); NULL for dev "
        "sessions."
    ),
    "COLUMN auth_session.idle_expires_at": (
        "Sliding expiry, extended by activity; never after absolute_expires_at."
    ),
    "COLUMN auth_session.absolute_expires_at": (
        "Hard end of the session (sign-in time + ADRIANO_SESSION_MAX_HOURS)."
    ),
    "TABLE auth_login": (
        "Pending OIDC sign-ins; a row is deleted when its callback consumes it "
        "(single-use state)."
    ),
    "COLUMN auth_login.id": "Hex SHA-256 of the sign-in state.",
    "COLUMN auth_login.payload": (
        "Fernet token of the PKCE verifier, nonce, return path and redirect URI"
        " as JSON."
    ),
    "TABLE poll_job": (
        "Poll requests for a namespace's ingest runner; finished jobs are "
        "pruned after 7 days."
    ),
    "COLUMN poll_job.namespace": "Namespace whose runner runs the job.",
    "COLUMN poll_job.source_id": (
        "Registration to poll; NULL polls the whole namespace. Not a foreign "
        "key, like intake_run.source_id."
    ),
    "COLUMN poll_job.trigger": "Who asked: api, cli or schedule.",
    "COLUMN poll_job.requested_by": (
        'Requester as {"display": name}; no secrets, no email.'
    ),
    "COLUMN poll_job.state": "pending, running, done or failed.",
    "COLUMN poll_job.runner_id": "Instance id of the runner that claimed it.",
    "COLUMN poll_job.outcome": (
        "Per polled registration: source_id, status and intake run id."
    ),
    "COLUMN poll_job.error": (
        "Why the job failed as a whole: code and message; NULL otherwise."
    ),
    "INDEX uq_poll_job_pending": (
        "One pending job per namespace and registration (NULL included); "
        "the enqueue's ON CONFLICT arbiter."
    ),
    "INDEX ix_poll_job_claim": "Oldest pending job of a namespace first.",
    "TABLE ingest_runner": (
        "The ingest runner of each namespace, as it last reported itself."
    ),
    "COLUMN ingest_runner.instance_id": (
        "Process of the runner: host, process id and a random suffix."
    ),
    "COLUMN ingest_runner.version": "Application version of the runner.",
    "COLUMN ingest_runner.poll_interval_minutes": (
        "ADRIANO_POLL_INTERVAL_MINUTES of the runner; 0 polls on request only."
    ),
    "COLUMN ingest_runner.heartbeat_at": (
        "Written every 15 s while the runner's loop is healthy; older than "
        "60 s means stale."
    ),
    "COLUMN ingest_runner.stopped_at": (
        "When the runner stopped; NULL while it runs."
    ),
    "COLUMN ingest_runner.activity": "Activity: idle or polling.",
    "COLUMN ingest_runner.current_job_id": "The poll job being run, if any.",
    "COLUMN ingest_runner.next_poll_at": (
        "When the next scheduled poll is due; NULL without a schedule."
    ),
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
        sa.Column("activity", sa.Text, nullable=False),
        sa.Column("current_job_id", UUID(as_uuid=True)),
        _ts("next_poll_at", nullable=True),
        sa.PrimaryKeyConstraint("namespace", name="pk_ingest_runner"),
        sa.CheckConstraint(
            "activity IN ('idle', 'polling')",
            name="ck_ingest_runner_activity",
        ),
        sa.CheckConstraint(
            "poll_interval_minutes >= 0",
            name="ck_ingest_runner_poll_interval_minutes",
        ),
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
    _create_source_registration()
    _create_revision()
    _create_record()
    _create_decision_event()
    _create_not_indexed()
    _create_intake_run()
    _create_auth_tables()
    _create_poll_job()
    _create_ingest_runner()
    _create_triggers()
    _create_comments()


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
    op.execute("DROP FUNCTION decision_event_append_only()")
    op.execute("DROP FUNCTION record_search_vector()")
