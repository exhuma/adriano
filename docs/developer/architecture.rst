Architecture
============

This page shows how Adriano fits together and why it is shaped this way.
It is written for architects who evaluate fit and risk,
and for developers who need the big picture before changing code.

The architecture was fixed with the product owner on 2026-10-19
and last revisited on 2026-12-27.
The reasoning behind each choice is recorded in :doc:`decisions/index`;
the domain model it serves is described in :doc:`domain/index`.

System context
--------------

Adriano indexes architecture decision records (Markdown files with YAML
frontmatter) that live in other systems,
keeps its own copy in PostgreSQL,
and runs an approval workflow on top of that copy.

.. md-mermaid::
   :caption: Adriano in context. Rounded: people and jobs.
             Double-sided: services Adriano relies on.
             Square: Adriano. Cylinder: data.
   :name: context-diagram

   flowchart LR
     reader(["Reader or reviewer<br/>(browser)"]):::cat1
     manager(["Manager of a space<br/>(browser)"]):::cat1
     ci(["CI pipeline"]):::cat1
     idp[["OIDC identity provider"]]:::cat2
     subgraph adriano["Adriano"]
       spa["Frontend<br/>Vue SPA, served by the API"]:::cat3
       api["Backend API<br/>FastAPI, stateless"]:::cat3
       runner["Runner<br/>built in, or elsewhere"]:::cat3
     end
     db[("PostgreSQL")]:::cat4
     git[["Git repositories,<br/>GitLab projects"]]:::cat2
     fs[["ADR folder on disk"]]:::cat2

     reader -- "loads the app, calls /api" --> spa
     reader -- "signs in: Auth Code + PKCE" --> idp
     spa -- "same-origin /api calls" --> api
     api -- "fetches discovery and JWKS" --> idp
     ci -- "pushes candidates with a push token" --> api
     manager -- "manages spaces and sources" --> spa
     runner -- "asks for work, delivers files" --> api
     runner -- "reads the published branch" --> git
     runner -- "reads the files" --> fs
     api -- "reads and writes catalog data" --> db

Spaces
   People divide the catalog into spaces and manage them in Adriano
   (:doc:`decisions/0031-spaces-in-the-database`).
   Every source belongs to one; an ADR is identified by its space and
   UUID; permissions, visibility and the approval settings are per
   space.

Visitors, readers and reviewers
   Use the single-page app in a browser.
   Visitors without a session read the published level of the public
   spaces.
   Readers and reviewers sign in at the organisation's OIDC provider
   through the backend, which keeps the tokens and gives the browser a
   session cookie.

Agents
   Read with a token that belongs to a user what that user may read.

Managers
   Decide who gets into a space, add its sources, and create the push
   tokens for CI.

Operators
   Deploy Adriano and decide which servers, folders and access tokens
   the runner may use.
   See :doc:`/operator/index`.

CI pipelines
   Push candidate ADRs from feature branches through
   ``PUT`` or ``POST /api/v1/candidates``,
   authenticated with a push token of a source.

Sources
   Are git repositories, groups and projects of GitLab, and folders.
   Only a runner of the library ``purveyor`` reads them: the one that
   the web process starts, or one that somebody runs elsewhere.

OIDC provider
   Signs people in and issues their access tokens.
   The backend is its confidential client.

PostgreSQL
   Holds everything Adriano knows: spaces, sources and the files they
   delivered, record rows, immutable content snapshots and decision
   events.

In the bundled ``docker-compose.yml`` stack the ``adriano`` container
is the only published entry point.
It serves the SPA and the API, starts the built-in runner and applies
the migrations when it starts.

Concern map and layering
------------------------

The backend is one deployable (a modular monolith).
Each concern lives in its own package,
and calls flow only downward:

.. md-mermaid::

   flowchart TD
     ui["frontend/<br/>Vue 3 + Vuetify SPA"]
     routers["app.routers<br/>HTTP boundary, schemas"]
     auth["app.auth<br/>sign-in, access"]
     services["app.services<br/>ingest, sync, intake,<br/>search, decisions"]
     domain["app.domain<br/>pure parsing, hashing,<br/>links, approval"]
     spaces["app.spaces<br/>settings, push tokens,<br/>runners"]
     purveyor["purveyor (library)<br/>spaces, members, sources,<br/>delivery of files"]
     storage["app.storage<br/>store port, PostgreSQL implementation"]
     db[("PostgreSQL")]

     ui -- "session cookie, JSON" --> routers
     routers -- "authenticates and authorizes" --> auth
     routers -- "calls" --> services
     services -- "uses pure functions" --> domain
     services -- "reads and writes through the port" --> storage
     routers -- "manage a space" --> spaces
     spaces -- "calls" --> purveyor
     purveyor -- "files are complete" --> spaces
     spaces -- "sync" --> services
     storage -- "SQL" --> db
     purveyor -- "SQL" --> db

:mod:`app.domain`
   Pure logic with no I/O: frontmatter parsing and validation,
   the ADR identity (:mod:`app.domain.identity`) and the visibility
   value (:mod:`app.domain.visibility`), the canonical digest,
   relationship resolution, approval-state evaluation, erratum body
   parsing.
   It imports neither FastAPI, SQLAlchemy nor httpx,
   so it is tested with plain unit tests.

:mod:`app.services`
   Use cases.
   They take a ``CatalogStore`` from :mod:`app.storage.port` and plain
   values, and return plain dataclasses.
   They never import FastAPI.

:mod:`app.storage`
   :mod:`app.storage.port` defines the DB-neutral ``CatalogStoreProvider``
   and ``CatalogStore`` protocols and their value types;
   :mod:`app.storage.postgres` is the only implementation.
   No ORM object crosses the port.
   The port is also the one access choke point: every read method
   takes the caller's ``visibility`` as a required keyword and filters
   by it in SQL (:doc:`security`).

The library ``purveyor``
   Owns spaces, members, linked roles, invitations, sources, runners
   and the interface over which runners deliver files.
   Its services enforce their own rules; Adriano's routers only map
   their answers to HTTP and end the transaction.

:mod:`app.spaces`
   Adriano's side of the library: its services over one session
   (:mod:`app.spaces.library`), the settings that Adriano adds to a
   space (:mod:`app.spaces.settings`), push tokens
   (:mod:`app.spaces.push_tokens`), and the runner interface with the
   built-in runner (:mod:`app.spaces.runners`).

:mod:`app.routers` and :mod:`app.schemas`
   The HTTP boundary: request parsing, Pydantic response models,
   access dependencies.
   Each route is an anonymous read, session-only, person-only or push
   route and carries the matching guard (:doc:`security`).
   A route addressing an object checks the caller's access to the
   object's space; what the caller cannot read answers 404.
   Domain errors from :mod:`app.errors` are mapped to HTTP statuses with a
   flat ``{detail, code}`` body.

:mod:`app.auth`
   Who sends a request: a person with a session cookie, an agent with a
   token, or an anonymous visitor (:mod:`app.auth.deps`).
   The library ``turnstile`` runs the sign-in and stores the sessions in
   PostgreSQL (:mod:`app.auth.sign_in`,
   :doc:`decisions/0030-shared-sign-in`).
   Also here: the access per space (:mod:`app.auth.access`): what a
   caller may do there, and the
   :class:`~app.domain.visibility.Visibility` derived from it.

:mod:`app.composition`
   Gives the routes the storage and the services of the library over
   one database session.
   It is the only module that names the PostgreSQL store.

One rule follows from this layering (see :doc:`invariants`): no
request of a user reads a source.
Browse, search, detail, diff and sources requests reach
``services → storage → PostgreSQL`` only, and "Sync now" only queues
work for a runner.

Data flows
----------

Sync path
~~~~~~~~~

A sync brings the published records of one source in line with its
files.

.. md-mermaid::

   sequenceDiagram
     participant W as Runner
     participant L as purveyor (in the API)
     participant Y as services.sync
     participant S as CatalogStore (PostgreSQL)

     W->>L: claim a job (waits until there is one)
     L-->>W: source, include pattern, access token
     W->>W: read the repository, GitLab or folder
     W->>L: list the files of each project
     L-->>W: the hashes it does not have yet
     W->>L: send those contents, finish the job
     L->>Y: on_synced(), in the same transaction
     Y->>S: lock the space
     Y->>S: compare files with rows and not-indexed entries
     Y->>S: insert, update, move or delete rows
     Y->>S: write or clear not-indexed entries
     Y-->>L: problems for the managers
     L-->>W: done

When a sync is due, because the interval passed or a manager pressed
"Sync now", the library queues a job, and the first runner that can
read the source takes it.
The library keeps the files of every source, so Adriano always
compares against the complete set (:mod:`app.services.sync`):

1. A file whose content, link, author and ref are unchanged is
   skipped.
2. New and changed files are parsed and written under the UUID holder
   rule (:doc:`domain/records`); the ones without a usable UUID are
   listed as not indexed.
3. A record whose file is gone is deleted, unless another file that
   waited with the same UUID takes it over.

Everything happens in the transaction that makes the new files the
present ones: a sync that fails changes nothing.
A project that could not be read keeps its former files, so its records
stay.
A document that Adriano fails to process is reported as a problem and
does not affect the others.
A sync never touches candidates.

Push path
~~~~~~~~~

CI submits candidates from branches other than the published ref.

.. md-mermaid::

   sequenceDiagram
     participant CI as CI job
     participant R as candidates router
     participant I as intake service
     participant G as ingest (shared with the sync)
     participant S as CatalogStore (PostgreSQL)

     CI->>R: PUT or POST /api/v1/candidates, push token
     R->>I: submit_candidate()
     I->>S: find the source of the token, lock its space
     I->>I: check body, project and ref
     I->>G: prepare_document(): parse, validate, hash, render
     I->>I: document UUID must equal adr_uuid
     I->>I: UUID unheld in the space, or held in the same project, else 409
     I->>G: ingest_document() as CANDIDATE
     G->>S: put revision, upsert candidate row
     I->>S: remember the delivery id and the answer
     R-->>CI: 200 or 201 with server digest and issues
     Note over I,S: a refused document is listed as not indexed

Push intake and the sync share :mod:`app.services.ingest`:
``prepare_document`` parses, validates, hashes and renders,
``ingest_document`` stores the snapshot and upserts the row.
Push always writes a candidate row, so it can never replace or delete a
published row, and it never asks the server of the source.
The full check order and error codes are in the :mod:`app.services.intake`
docstring.

Read path
~~~~~~~~~

.. md-mermaid::

   sequenceDiagram
     participant B as Browser (SPA)
     participant R as records router
     participant Q as search / record_detail services
     participant S as CatalogStore (PostgreSQL)

     B->>R: GET /api/v1/records?q=...&filters
     R->>Q: search_records(visibility)
     Q->>S: count + one page query (FTS, filters, approval state, visibility)
     S-->>Q: rows
     Q-->>R: page of items
     R-->>B: JSON
     B->>R: GET /api/v1/spaces/{space}/records/{uuid}
     R->>Q: get_record_detail(visibility)
     Q->>S: record, siblings, related rows, errata, decisions
     S-->>Q: rows
     Q-->>R: assembled detail
     R-->>B: JSON

A search is a count query plus one page query,
with the approval state computed in SQL
(plus one lookup for the titles of the decisions that erratum hits
correct).
A detail request runs a handful of targeted queries whose number is
bounded by the record's own links and errata, never by catalog size.
No read ever reaches a source.
Every query passes the caller's visibility, so a record in a space
the caller cannot read behaves as if it did not exist
(:doc:`security`).
See :doc:`performance` for the measured cost.

Decision path
~~~~~~~~~~~~~

.. md-mermaid::

   sequenceDiagram
     participant B as Reviewer (SPA)
     participant R as decisions router
     participant D as decisions service
     participant S as CatalogStore (PostgreSQL)

     B->>R: POST /api/v1/spaces/{space}/records/{uuid}/decisions
     R->>D: record_decision(action, comment, expected_digest)
     D->>S: load record and the events of its space and UUID
     D->>D: settings of the space, permission, approvable,<br/>self-approval, digest
     D->>S: append_decision() with ON CONFLICT DO NOTHING
     alt no earlier decision for space, UUID and digest
       S-->>D: event stored
       D-->>R: decision
       R-->>B: 201 with the event
     else another decision won the race
       S-->>D: DecisionExistsError
       R-->>B: 409 already_decided
     end

The decision binds to the ADR's space and UUID and the digest of
its current content.
The server sets the event id and timestamp.
See :doc:`domain/approval` for the rules.

Storage and concurrency
-----------------------

PostgreSQL (psycopg 3, SQLAlchemy 2, Alembic) is the only stateful
service.
It covers both durable storage and full-text search:
``record.search`` is a weighted ``tsvector`` maintained by a trigger and
indexed with GIN.
Alembic owns the schema.
The two libraries bring their own migrations, which run before
Adriano's, under the same lock.
See :doc:`domain/schema` for the tables.

Concurrent writers are made safe by three mechanisms:

Advisory lock per space
   Every sync and every push takes
   ``pg_advisory_xact_lock(<lock space>, hashtext(space))``
   (``CatalogStore.lock_space``), because a UUID is unique across all
   sources of a space.
   The lock lives exactly as long as the transaction,
   so it is released on commit or rollback and works across processes
   and replicas.

``ON CONFLICT`` upserts
   Record rows are upserted against the primary key
   ``(space, adr_uuid, kind, ref)`` and the partial unique index
   of published rows (one per space and UUID, whichever
   source or project holds it).
   Revisions are inserted with ``ON CONFLICT DO NOTHING``,
   since a digest names the same content forever.

Unique constraints as the arbiter
   ``uq_decision_event_space_uuid_digest`` allows one decision per
   space, UUID and digest.
   A losing concurrent decision gets HTTP 409, never a silent
   overwrite.
   ``POST /api/v1/candidates`` and ``delivery_id`` deduplication use
   the same pattern.

Stateless replicas
~~~~~~~~~~~~~~~~~~

The backend process holds no state between requests:
identity comes from the session or token row in PostgreSQL,
spaces and catalog data from PostgreSQL,
and settings from the environment at startup.
Any number of replicas and Uvicorn workers can run against one database
(the container default is four workers).
Every worker starts a built-in runner; they share the jobs in the
database, so more replicas never read a source more often.

What we deliberately do not run
-------------------------------

No distributed queue or event bus
   Reading a source is a periodic batch job.
   The jobs are rows in PostgreSQL.
   A queue would add an operational dependency without solving a
   problem this workload has.

No separate search cluster
   PostgreSQL full-text search meets the latency target at the
   catalog's scale (thousands of records, not millions);
   see :doc:`performance`.
   Elasticsearch or OpenSearch would double the stateful services to
   operate and back up.

No microservices
   The package boundaries above already separate parsing, sources,
   intake, persistence and the web layer.
   Network boundaries would add latency, versioning and partial-failure
   modes with no benefit for one team at this scale.

The trade-off is explicit: one database is a single failure domain for
the whole catalog.
Backup, restore and retention of the audit data are operator concerns,
documented in :doc:`/operator/index`.

Frontend architecture
---------------------

The frontend is a Vue 3 single-page app built with Vite and TypeScript,
using Vuetify 4 for components and theming
(see :doc:`decisions/0017-vuetify-first`).

Routes
   ``/`` (search landing page), ``/spaces/:ns/records/:uuid`` (record or
   erratum page), ``/spaces/:ns/records/:uuid/candidates/:ref`` (a
   candidate of it),
   ``/sources`` (status of the sources), ``/not-indexed`` and
   ``/not-indexed/entry`` (documents that cannot be indexed; these two
   need a session) and a not-found route.

State
   No global store.
   Composables (``useSearchQuery``, ``useRecordDetailView``,
   ``useDecision``, ``useMe`` and others) hold view state;
   search terms, filters and sort live in the URL query so they can be
   shared.

API access
   ``src/api/index.ts`` is a small ``fetch`` wrapper with a pluggable
   token provider and 401 handling.
   Response types are generated from the backend's OpenAPI schema
   into ``src/types/openapi.ts`` with ``npm run gen:types``.

Authentication
   The SPA holds no tokens.
   It restores the session from ``GET /auth/session`` on load,
   browses the public spaces while signed out
   (``GET /api/v1/me`` answers anonymous callers),
   and navigates to ``/auth/login`` to sign in; the backend is the OIDC
   client (see :doc:`security` and
   :doc:`decisions/0030-shared-sign-in`).

Runtime configuration
   The API process renders ``/config.js`` (the API is always on the same
   origin) and adds the Content-Security-Policy to every response.

Rendered Markdown
   The API returns HTML that was sanitized with nh3 at ingest;
   only that field is rendered with ``v-html``.
