"""
Triggers and comments: search vector, append-only decisions, COMMENT ON.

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
- ``COMMENT ON`` for the non-obvious tables, columns and indexes of
  ``0001_initial`` (``_COMMENTS``) and for the triggers.

Revision ID: 0002_triggers_and_search
Revises: 0001_initial
Create Date: 2026-11-27
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_triggers_and_search"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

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


#: ``COMMENT ON`` text per object of ``0001_initial``.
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
    "COLUMN ingest_runner.state": "Activity: idle, polling or stopped.",
    "COLUMN ingest_runner.current_job_id": "The poll job being run, if any.",
    "COLUMN ingest_runner.next_poll_at": (
        "When the next scheduled poll is due; NULL without a schedule."
    ),
}


def _comment(target: str, text: str | None) -> None:
    """
    Set or clear the comment of one database object.

    :param target: ``TABLE t``, ``COLUMN t.c`` or ``INDEX i``.
    :param text: The comment; ``None`` clears it.
    """
    if text is None:
        op.execute(f"COMMENT ON {target} IS NULL")
        return
    # Static constants of this migration; quotes escaped anyway.
    escaped = text.replace("'", "''")
    op.execute(f"COMMENT ON {target} IS '{escaped}'")


def upgrade() -> None:
    """Create the search and append-only triggers and the comments."""
    op.execute(_SEARCH_FUNCTION)
    op.execute(_SEARCH_TRIGGER)
    op.execute(_APPEND_ONLY_FUNCTION)
    for trigger in _APPEND_ONLY_TRIGGERS:
        op.execute(trigger)
    op.execute(
        "COMMENT ON TRIGGER decision_event_no_truncate ON decision_event "
        "IS 'Refuses TRUNCATE: decision history is append-only.'"
    )
    for target, text in _COMMENTS.items():
        _comment(target, text)


def downgrade() -> None:
    """Clear the comments, drop the triggers and their functions."""
    for target in _COMMENTS:
        _comment(target, None)
    op.execute("DROP TRIGGER decision_event_no_truncate ON decision_event")
    op.execute("DROP TRIGGER decision_event_append_only ON decision_event")
    op.execute("DROP TRIGGER record_search_vector ON record")
    op.execute("DROP FUNCTION decision_event_append_only()")
    op.execute("DROP FUNCTION record_search_vector()")
