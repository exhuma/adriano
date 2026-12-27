Database schema
===============

The schema is owned by the Alembic migrations in
``backend/alembic/versions``;
:mod:`app.storage.postgres.models` only mirrors it for querying and is
never used to create tables outside tests.
Triggers and column comments exist only in the migrations.

Migrations
----------

``0001_baseline``
   All tables, the unique key ``(id, namespace)`` of
   ``source_registration``, the composite foreign keys of ``record``
   and ``not_indexed`` to it, the partial unique index
   ``uq_record_published_uuid``,
   the GIN index on the search vector and the partial expression index
   on ``links ->> 'corrects'``.
   The search-vector trigger and the append-only triggers on
   ``decision_event`` (``UPDATE``, ``DELETE`` and ``TRUNCATE``) with
   their functions, and ``COMMENT ON`` for the non-obvious objects.

Every migration is hand-written and has a working ``downgrade()``.
A migration never imports from ``app``: it has to do the same in three
years as on the day it was written.

``adriano migrate`` refuses a database at a revision that is not in
``backend/alembic/versions`` before it changes anything.

Tables
------

.. md-mermaid::

   erDiagram
     source_registration ||--o{ record : "source_id, namespace"
     source_registration ||--o{ not_indexed : "source_id, namespace"
     revision ||--o{ record : "digest, previous_digest"
     revision ||--o{ decision_event : "digest"
     revision ||--o{ not_indexed : "digest"
     record }o..o{ decision_event : "namespace, adr_uuid, no FK"

     source_registration {
       text id PK "id from catalog.yaml"
       text namespace "fixed once stored"
       text type "filesystem or gitlab"
       jsonb config "secrets excluded"
       bool enabled
       text last_status "never ok partial failed disabled"
     }
     revision {
       text digest PK "sha256-v1:hex"
       text content "canonical text"
     }
     record {
       text namespace PK "namespace of the registration"
       uuid adr_uuid PK "the authored UUID"
       text kind PK "published or candidate"
       text ref PK
       text source_id FK "with namespace"
       text project
       text path
       text digest FK
       text previous_digest FK
       text record_kind "decision or erratum"
       boolean draft "draft: true in the header"
       jsonb links
       jsonb erratum "errata only"
       tsvector search
     }
     decision_event {
       uuid id PK
       text namespace
       uuid adr_uuid
       text digest FK
       text action "accepted or rejected"
       text actor_issuer
       text actor_subject
       text policy_id
       int policy_version
       timestamptz created_at
     }
     not_indexed {
       text source_id PK "with namespace as FK"
       text namespace
       text project PK
       text path PK
       text ref PK
       text origin "poll or push"
       jsonb reasons
       text digest FK "nullable"
       uuid holder_uuid "duplicates only, same namespace"
       timestamptz first_seen_at
       timestamptz last_seen_at
     }
     intake_run {
       uuid id PK
       text source_id "no FK"
       text kind "poll or push"
       text delivery_id
       text status "running ok partial failed"
     }

``source_registration``
   One row per registration in ``catalog.yaml``, synced at startup by
   the web (every namespace) and by each namespace's ingest runner
   (its own).
   ``namespace`` is part of the unique key ``(id, namespace)``, which
   ``record`` and ``not_indexed`` reference, so a row's namespace is
   its registration's.
   The sync never updates the namespace of a stored registration: it
   disables a registration the file moves to another namespace.
   Removed registrations are disabled with a ``config_error``, never
   deleted, so their records and not-indexed entries keep their
   foreign keys.
   Also holds poll status: ``last_attempt_at``, ``last_success_at``,
   ``last_status`` and ``last_error`` (JSON, no secrets).

``revision``
   Immutable, content-addressed snapshots: the canonical text of every
   content version ever indexed, keyed by digest.
   Diffs and approval evidence refer to it.
   Rows are inserted with ``ON CONFLICT DO NOTHING`` and are never
   updated.

``record``
   One row per published ADR or candidate (see :doc:`records`).
   The primary key is ``(namespace, adr_uuid, kind, ref)``; source,
   project and path are plain attributes.
   Beyond the columns in the diagram it stores ``change_token``,
   ``metadata`` (the parsed frontmatter), ``title`` and
   ``title_source``, ``decision_date`` and ``decision_date_inferred``,
   ``rendered_html`` (sanitized), ``issues`` (per-document issues),
   ``source_url``, ``author``, and the timestamps ``first_seen_at``,
   ``updated_at`` and ``last_seen_at``.

``decision_event``
   The append-only approval history (see :doc:`approval`).
   Beyond the diagram it stores ``actor_display``,
   ``actor_email``, ``comment`` and ``provenance``
   (kind, source, project, ref, path and source URL at decision time,
   a snapshot that is never read back as a reference).
   It refers to the ADR by ``(namespace, adr_uuid)``, not by foreign
   key, because the decision outlives any one row: a published row
   created later in the same namespace with the same UUID and digest
   inherits the decision.
   The same UUID and digest in another namespace is another decision.

``not_indexed``
   One row per document intake could not index, keyed by location and
   ref (see :doc:`records`).
   Its ``namespace`` is its registration's, enforced by the composite
   foreign key.
   It stores the ``reasons`` (JSON issues), the digest of the rejected
   content in ``revision`` when it could be read, ``holder_uuid`` (a
   UUID of the same namespace) for a duplicate, ``change_token`` (so a
   poll can skip an unchanged file; empty makes the next poll read it
   again) and ``source_url``.
   Rows are removed only by intake.

``intake_run``
   One row per poll of a registration and per push request,
   with ``identity`` (who triggered it, no secrets), ``started_at``,
   ``finished_at``, ``counts`` and ``errors``.
   ``source_id`` has no foreign key so that refused pushes naming an
   unknown registration are still logged.

``poll_job``
   One row per poll request of a namespace: ``namespace``,
   ``source_id`` (null for the whole namespace), ``trigger`` (``api``,
   ``cli`` or ``schedule``), ``requested_by`` (the display name only),
   ``state`` (``pending``, ``running``, ``done`` or ``failed``), the
   timestamps ``requested_at``, ``started_at`` and ``finished_at``,
   the ``runner_id`` that ran it, its ``outcome`` (per registration)
   and, for a failed job, its ``error`` (``code`` and ``message``).
   The namespace's runner claims pending rows and prunes finished
   ones after seven days.
   It has no foreign keys, like ``intake_run``.

``ingest_runner``
   One row per namespace: the runner's heartbeat, start and stop
   times, its poll interval, the time of its next scheduled poll and
   what it is doing.
   The web derives a runner's state (``ok``, ``stale``, ``stopped`` or
   ``none``) from the heartbeat, computed in SQL by the database
   clock.

Constraints and indexes
-----------------------

``uq_source_registration_id_namespace``
   Unique ``(id, namespace)``, so children can reference both.

``fk_record_registration``, ``fk_not_indexed_registration``
   Foreign keys ``(source_id, namespace)`` to
   ``source_registration (id, namespace)``.
   A record or Not indexed entry cannot carry another namespace than
   its registration.

``uq_record_published_uuid``
   Unique ``(namespace, adr_uuid)`` where ``kind = 'published'``:
   one published row per ADR.
   Together with the primary key ``(namespace, adr_uuid, kind, ref)``
   it also makes candidates unique per ADR and ref.

``ix_record_location``
   ``(source_id, project, path)``, not unique.
   A listing knows paths before it knows content, so change-token
   lookups use it.

``ix_record_search``
   GIN index on ``record.search``.

``ix_record_links_corrects``
   Partial expression index on ``links ->> 'corrects'``, only for rows
   that have the link (errata).

``uq_poll_job_pending``
   Unique ``(namespace, source_id)`` where ``state = 'pending'``,
   with ``NULLS NOT DISTINCT`` so a whole-namespace request counts
   once: at most one pending job per namespace and registration.
   Enqueueing uses it as the ``ON CONFLICT`` arbiter.

``uq_decision_event_ns_uuid_digest``
   Unique ``(namespace, adr_uuid, digest)``:
   one formal decision per content revision.
   It also serves every approval-state lookup.

``uq_intake_run_delivery``
   Unique ``(source_id, delivery_id)`` where ``delivery_id`` is set,
   for retry deduplication of pushes.

``CHECK`` constraints restrict the enumerated text columns
(``kind``, ``title_source``, ``record_kind``, ``action``,
``last_status``, ``origin`` of a not-indexed entry, intake ``kind`` and
``status``).

Triggers
--------

``record_search_vector``
   ``BEFORE INSERT OR UPDATE OF title, adr_uuid, project, path, digest``
   on ``record``.
   It reads the body from ``revision`` and builds the weighted vector:
   title (A); UUID, project and path, with the path also split at ``/``
   and ``.`` (B); the body with the ``simple`` configuration (C);
   the body with ``english`` stemming (D).
   A trigger is used instead of a generated column because the body
   lives in another table.

``decision_event_append_only``
   A statement-level ``BEFORE UPDATE OR DELETE`` trigger that raises
   ``restrict_violation``, so even an ``UPDATE`` matching no rows fails.

``decision_event_no_truncate``
   The same function for ``TRUNCATE``.

The triggers protect against application bugs and mistakes, not against
a table owner or superuser, who can drop them.
Running the application as a role that does not own the tables is the
stronger, still non-cryptographic, mitigation;
see :doc:`/developer/security`.
