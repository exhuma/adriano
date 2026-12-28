Database schema
===============

The schema is owned by the Alembic migrations in
``backend/alembic/versions``;
:mod:`app.storage.postgres.models` only mirrors it for querying and is
never used to create tables outside tests.
Triggers and column comments exist only in the migrations.

Migrations
----------

``0001_catalog``
   All tables, the partial unique index ``uq_record_published_uuid``,
   the GIN index on the search vector and the partial expression index
   on ``links ->> 'corrects'``.
   The search-vector trigger and the append-only triggers on
   ``decision_event`` (``UPDATE``, ``DELETE`` and ``TRUNCATE``) with
   their functions, and ``COMMENT ON`` for the non-obvious objects.

The tables ``turnstile_*`` and ``purveyor_*`` belong to the libraries.
Their migrations run first, under the same lock, and Adriano's foreign
keys refer to them.

Every migration is hand-written and has a working ``downgrade()``.
A migration never imports from ``app``: it has to do the same in three
years as on the day it was written.

``adriano migrate`` refuses a database at a revision that is not in
``backend/alembic/versions`` before it changes anything.

Tables
------

.. md-mermaid::

   erDiagram
     purveyor_space ||--o| space_settings : "space_id"
     purveyor_space ||--o{ decision_event : "slug, restrict"
     purveyor_space ||--o{ purveyor_source : "cascade"
     purveyor_source ||--o{ record : "source_id, cascade"
     purveyor_source ||--o{ not_indexed : "source_id, cascade"
     purveyor_source ||--o{ push_token : "source_id, cascade"
     purveyor_source ||--o{ push_delivery : "source_id, cascade"
     revision ||--o{ record : "digest, previous_digest"
     revision ||--o{ decision_event : "digest"
     revision ||--o{ not_indexed : "digest"
     record }o..o{ decision_event : "space, adr_uuid, no FK"

     space_settings {
       uuid space_id PK
       text visibility "members signed_in public"
       boolean approval_required
       boolean allow_self_approval
     }
     revision {
       text digest PK "sha256-v1:hex"
       text content "canonical text"
     }
     record {
       text space PK "short name of the space"
       uuid adr_uuid PK "the authored UUID"
       text kind PK "published or candidate"
       text ref PK
       uuid source_id FK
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
       text space FK
       uuid adr_uuid
       text digest FK
       text action "accepted or rejected"
       text actor_id
       timestamptz created_at
     }
     not_indexed {
       uuid source_id PK
       text space
       text project PK
       text path PK
       text ref PK
       text origin "sync or push"
       jsonb reasons
       text digest FK "nullable"
       uuid holder_uuid "duplicates only, same space"
       timestamptz first_seen_at
       timestamptz last_seen_at
     }
     push_token {
       uuid id PK
       uuid source_id FK
       text name
       text token_hash "SHA-256"
       text created_by
       timestamptz last_used_at
     }
     push_delivery {
       uuid source_id PK
       text delivery_id PK
       jsonb result "the first answer"
     }

``space_settings``
   What Adriano adds to a space of the library.
   A space without a row has the defaults.

``revision``
   Immutable, content-addressed snapshots: the canonical text of every
   content version ever indexed, keyed by digest.
   Diffs and approval evidence refer to it.
   Rows are inserted with ``ON CONFLICT DO NOTHING`` and are never
   updated.

``record``
   One row per published ADR or candidate (see :doc:`records`).
   The primary key is ``(space, adr_uuid, kind, ref)``; source,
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
   It refers to the ADR by ``(space, adr_uuid)``, not by foreign
   key, because the decision outlives any one row: a published row
   created later in the same space with the same UUID and digest
   inherits the decision.
   The same UUID and digest in another space is another decision.
   Its foreign key to the space keeps a space with decisions from being
   deleted; none refers to a source, so decisions outlive it.

``not_indexed``
   One row per document intake could not index, keyed by location and
   ref (see :doc:`records`).
   It stores the ``reasons`` (JSON issues), the digest of the rejected
   content in ``revision`` when it could be read, ``holder_uuid`` (a
   UUID of the same space) for a duplicate, ``change_token`` (so a
   sync can skip an unchanged file; empty makes the next sync look at it
   again) and ``source_url``.
   Rows are removed only by intake, or with their source.

``push_token``
   The tokens that CI pushes candidates with, as hashes.

``push_delivery``
   The answer to every accepted push that named a ``delivery_id``, so
   that a retry gets the same one.

The space of a record
---------------------

``record.space`` and ``not_indexed.space`` repeat the short name of the
source's space, because every query filters by it.
They have no foreign key of their own: a sync would lock the space with
every row while the removal of a source holds that lock, and both would
wait for each other.
A source never changes its space, and a space never its short name.

Constraints and indexes
-----------------------

``uq_record_published_uuid``
   Unique ``(space, adr_uuid)`` where ``kind = 'published'``:
   one published row per ADR.
   Together with the primary key ``(space, adr_uuid, kind, ref)``
   it also makes candidates unique per ADR and ref.

``ix_record_location``
   ``(source_id, project, path)``, not unique.
   A sync compares files with rows by location.

``ix_record_search``
   GIN index on ``record.search``.

``ix_record_links_corrects``
   Partial expression index on ``links ->> 'corrects'``, only for rows
   that have the link (errata).

``uq_decision_event_space_uuid_digest``
   Unique ``(space, adr_uuid, digest)``:
   one formal decision per content revision.
   It also serves every approval-state lookup.

``CHECK`` constraints restrict the enumerated text columns
(``visibility``, ``kind``, ``title_source``, ``record_kind``,
``action`` and ``origin``).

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
