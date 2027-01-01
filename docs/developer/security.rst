Security
========

This page is the developer-level threat model:
who can do what, how each path is authenticated,
and which controls a change must not weaken.
Deployment hardening (TLS, secrets in the platform, database roles,
backups) is an operator task, see :doc:`/operator/index`.
The rules that tests pin are listed in :doc:`invariants`.

Assets and actors
-----------------

What needs protecting
   The approval history (``decision_event``) and the content snapshots
   it refers to; the catalog content itself (internal decisions);
   the access tokens of sources, runner tokens and CI push tokens.

Who acts
   Anonymous visitors (browser, no cookie), who read the public
   spaces at the published level (``GET`` and ``HEAD`` only),
   readers and reviewers (browser, session cookie),
   managers of a space (session with ``manage`` there),
   administrators of the instance (session with an admin role),
   agents (bearer token of a user, read only),
   CI pipelines (push token), runners (runner token),
   and anyone on the network who can reach the frontend.
   An anonymous caller is an ordinary actor with no principal:
   :class:`~app.auth.deps.Caller` holds ``principal=None``, and its
   access lists the public spaces as published
   (:doc:`decisions/0028-public-namespaces`).

Trust boundaries
   The browser, CI, the runners and the sources are untrusted input.
   The OIDC provider is trusted to authenticate people.
   PostgreSQL is trusted storage, but not tamper-evident
   (see `Audit integrity`_).

Authentication paths
--------------------

.. md-mermaid::

   flowchart TD
     req(["request"])
     pub{"/healthz, /openapi.json<br/>or /api/docs?"}
     intake{"/api/v1/candidates?"}
     push["push-token check<br/>app.services.intake"]
     runner{"/api/runner?"}
     delivery["runner-token check<br/>purveyor"]
     bearer{"Authorization<br/>header?"}
     agent["agent<br/>acts for its owner"]
     cookie{"session cookie?"}
     anonymous["anonymous caller<br/>public spaces only"]
     csrf{"unsafe method:<br/>CSRF header, Origin"}
     sess["server-side session<br/>refresh if expiring"]
     deny["401 unauthorized"]
     forbid["403 cross_site"]
     person["person"]
     guard["route guard<br/>require_visible, require_session,<br/>require_person or require_any"]

     req --> pub
     pub -- "yes" --> pubok["public, no record data"]
     pub -- "no" --> intake
     intake -- "yes" --> push
     intake -- "no" --> runner
     runner -- "yes" --> delivery
     runner -- "no" --> bearer
     bearer -- "valid token" --> agent
     bearer -- "invalid" --> deny
     bearer -- "none" --> cookie
     cookie -- "none" --> anonymous
     cookie -- "yes" --> csrf
     csrf -- "fails" --> forbid
     csrf -- "ok" --> sess
     sess -- "valid" --> person
     sess -- "unknown, ended or refused by IdP" --> deny
     anonymous --> guard
     agent --> guard
     person --> guard

People and agents
   The library `turnstile <https://github.com/exhuma/turnstile>`_ runs
   the whole sign-in (:doc:`decisions/0030-shared-sign-in`): the OIDC
   flow with PKCE as a confidential client, token validation, sessions,
   cookies, the CSRF check and agent tokens.
   Its `documentation
   <https://github.com/exhuma/turnstile/blob/v0.2.0/docs/sign-in.md>`_
   describes how.
   Adriano hands it the settings (:mod:`app.auth.sign_in`), asks it who
   sends a request and decides what they may do (:mod:`app.auth.deps`,
   :mod:`app.auth.access`).
   The web does not start with an incomplete configuration.
   ``ADRIANO_OIDC_SIGN_IN_ROLES`` keeps out whoever has none of its
   roles, in the browser and with every kind of token (403).

   What a change in Adriano must keep:

   * A cookie or token that is not valid is 401 on any route, never an
     anonymous visit, so the web UI can sign in again.
   * Every route that decides or changes something uses
     :func:`~app.auth.deps.require_person`, which refuses agents.
     :attr:`Caller.decider <app.auth.deps.Caller>` is empty for an
     agent, so no answer offers it a decision.
   * Every unsafe request with a cookie needs the header
     ``X-CSRF-Protection: 1`` and, if it has an ``Origin``, that of the
     request itself.
     This check comes before the session lookup.
     Never allow the header in a CORS configuration.
   * The user is identified by the id that the library made up, not by
     an email address or the id at the provider.

What is stored
   The tables ``turnstile_*``: accounts (issuer and subject to user
   id), sessions with their claims and provider tokens, encrypted, and
   hashes of the agent tokens.
   The browser holds only an opaque ``__Host-`` cookie.
   Changing the key makes every stored session unreadable, which ends
   them.

Push tokens (CI)
   Each belongs to one source.
   A manager creates it; Adriano shows it once and stores its SHA-256
   hash, its name and when it was last used
   (:mod:`app.spaces.push_tokens`).
   The tokens are long random values, so a fast hash is enough.
   A push token authorizes writing candidates to its own source and
   nothing else; intake refuses sessions, and every other route
   answers 401 to a push token.
   Push requests carry no cookie and are exempt from the CSRF check.
   Intake authenticates *before* it parses the body, so an
   unauthenticated caller learns nothing about sources or the expected
   shape.

Runners
   The library ``purveyor`` serves ``/api/runner`` and checks the token
   of the runner, which it stores as a hash.
   A runner of a space gets jobs of that space only, a shared one those
   of every space that accepts shared runners.
   With a job it gets the access token of the source, if that is stored
   in Adriano, so a runner is trusted with the sources it may read.
   The `interface
   <https://github.com/exhuma/purveyor/blob/v0.4.0/docs/runner-interface.md>`__
   is documented by the library.

Frontend
   The SPA holds no tokens and talks only to its own origin.
   A page reload restores the session from the cookie.

Authorization
-------------

Spaces
   The catalog is divided into spaces
   (:doc:`decisions/0031-spaces-in-the-database`).
   An ADR is identified by ``(space, uuid)``, and every source belongs
   to exactly one space.
   Nothing is visible without a permission, except what a space opens
   to others.

Permissions
   ``read``, ``review`` and ``manage`` belong to a member, or to a role
   that the space links to them; the library ``purveyor`` stores them.
   ``review`` and ``manage`` include ``read``; ``manage`` does not
   include ``review``.
   :func:`app.auth.access.space_access` combines them with the
   visibility of the space, and
   :func:`app.spaces.settings.load_access` collects the result in a
   :class:`~app.auth.access.CallerAccess`: the spaces the caller can
   read, review and manage, and the public spaces it cannot read.
   The visibility ``signed_in`` gives ``read`` to every signed-in
   caller and never to an anonymous one.

Managing
   The routes that manage a space need a person
   (:func:`~app.auth.deps.require_person`), and the library checks
   ``manage`` in the space.
   Somebody who is not a member gets 404 there, also in a public space.
   Whoever may create spaces is set by ``ADRIANO_SPACE_CREATOR_ROLES``,
   and how many by ``ADRIANO_SPACES_PER_PERSON``.
   The short names in the configuration of a shared runner are reserved
   for administrators: whoever has such a space can use what the runner
   offers to it.
   Linking a role gives access to people who are not asked, so it needs
   an administrator who also manages the space.

   Opening a space puts its content into the search of everybody, so
   it needs such an administrator, too.
   Every manager can close it again.

Administrators
   Whoever holds a role of ``ADRIANO_OIDC_ADMIN_ROLES`` manages the
   shared runners and can appoint a manager of a space.
   This gives no access to content.
   An administrator could appoint themselves; the list of members then
   shows it to the other managers.

Published level
   A space with the visibility ``public`` is visible to every caller who
   cannot read it, anonymous or not, at the *published level*
   (:attr:`Visibility.published
   <app.domain.visibility.Visibility.published>`).
   At that level a caller sees the published rows of ADRs and errata,
   their links and their approval outcomes.
   It never sees candidates, Not indexed entries, sources,
   source state and location (``freshness`` and the provenance's
   ``source_url`` are null) or what authors did not publish: the
   actor, comment and provenance of a decision.
   What a published ADR's frontmatter names, such as ``signed-off-by``
   or an erratum's ``reported_by``, is published content and stays.
   Deciding and comparing revisions need ``read``
   (:meth:`~app.auth.access.CallerAccess.can_read`):
   an anonymous caller gets 401 for a diff, a signed-in one 403, and
   both before the record is looked up, so the answer is the same for
   every UUID of the space.
   The record detail tells the UI whether a diff is available
   (``diff_available``).

Route classes
   Every ``/api/v1`` route but ``/api/v1/me`` has one of four classes,
   and a guard that enforces it (:mod:`app.auth.deps`):

   * *Anonymous read*: :func:`~app.auth.deps.require_visible`.
     Anonymous callers pass when they see at least one space; a
     caller who sees nothing gets 401 (anonymous) or 403
     ``permission_required`` (signed in).
     Search, facets, and the record, candidate and diff routes.
   * *Session only*: :func:`~app.auth.deps.require_session`, or
     :func:`~app.auth.deps.require_any` which builds on it and then
     needs ``read`` on some space (403 ``permission_required``).
     An anonymous caller gets 401 before anything else.
     Sources and Not indexed.
   * *Person only*: :func:`~app.auth.deps.require_person`, which also
     refuses agents (403 ``forbidden``).
     Recording a decision and everything that manages a space.
   * *Push*: the push-token check, no session.

   ``/api/v1/me`` has no guard: it depends only on
   :func:`~app.auth.deps.get_caller` and answers 200 whatever the
   caller sees, with ``signed_in: false`` without a session cookie.
   Only the session check that every route shares refuses it: an
   expired or unknown cookie answers 401.

   The permission on the addressed object's space is enforced in the
   storage port, as below.
   ``tests/routers/test_access_matrix.py`` classifies every route.

The access choke point
   Every read method of the storage port
   (:class:`app.storage.port.CatalogStore`) takes the caller's
   :class:`~app.domain.visibility.Visibility` as a required keyword
   argument, ``visibility``, with no default.
   The PostgreSQL store adds the matching condition to the ``WHERE``
   clause of the query
   (:mod:`app.storage.postgres.visibility_sql`), so a row the caller
   may not see never leaves the database; nothing is filtered in
   Python afterwards.
   An empty visibility matches nothing.
   Services receive a visibility derived from the caller's access
   (:attr:`~app.auth.access.CallerAccess.visibility`,
   :attr:`~app.auth.access.CallerAccess.read_visibility`) and
   never build one themselves.
   Only system callers (ingest, syncs, push intake, seeding)
   use :meth:`Visibility.internal
   <app.domain.visibility.Visibility.internal>`.

The guard test
   ``tests/storage/test_port_visibility_guard.py`` walks every
   public method of the port.
   Each must be a write or lock on a fixed list, an exempt read with
   its reason on a fixed list, or take a keyword-only ``visibility``
   without a default.
   The PostgreSQL store must implement each method with the same
   signature.
   A new read method fails the test until it takes a visibility or is
   exempted with a reason.

Uniform 404
   A record, candidate, diff, source or Not indexed entry the
   caller cannot read answers 404 with the same code and body as one
   that does not exist, as does an unknown space in a path.
   An answer must never tell the two apart.
   For an anonymous caller, every such 404 carries the same hint,
   "sign in to see more", whether the object is hidden or unknown
   (:func:`app.errors.mark_anonymous`, set where the caller is
   authenticated).
   Signed-in callers get no hint.

Hidden linkers
   The page of a visible ADR also lists a hidden one that updates or
   obsoletes it.
   Like every link from another space, it does not change the display
   status, or whoever has a space could make the ADRs of others look
   obsolete (decision 0032).
   The storage returns such a linker **redacted in SQL**
   (:mod:`app.storage.postgres.record_listings`): only its space,
   which link type it holds and its draft flag leave the database.
   It comes back as a :class:`~app.domain.relationships.HiddenLink`,
   apart from the record summaries, so no link can resolve to it.
   The page shows it as a placeholder naming the space, except to
   a caller who sees the viewed record only at the published level:
   its placeholder carries no space, so a hidden space is not
   named (decision 0028).
   A published linker of a public space is not hidden: it is a
   visible row.
   A draft linker is dormant and not listed at all.
   An outbound link into a space the reader cannot read is a
   placeholder too, whether that space exists or not.
   It is never resolved and never reported missing, so it reveals
   neither whether the target exists nor whether the space does;
   only a reader of every space gets the
   ``unknown_space`` issue.
   The published level does not count as reading, or the issue would
   tell an anonymous caller whether a hidden space exists.

Decisions at the published level
   The decision events of a public space's published ADRs leave
   the database with ``actor_*``, ``comment`` and ``provenance`` set to
   null: the reads select them through
   :func:`~app.storage.postgres.visibility_sql.shown_if`, a ``CASE``
   on :func:`~app.storage.postgres.visibility_sql.fully_visible`
   (:mod:`app.storage.postgres.events`), the same way hidden linkers
   are redacted.
   Only decisions about published text are visible: on the present text
   of the published record, or recorded on a published record that has
   changed since
   (:func:`~app.storage.postgres.visibility_sql.decisions_visible`).
   Those on a proposal stay hidden with it.
   The approval state follows from the visible decisions, in the search
   as on the page of a record.
   It can therefore differ from what a reader sees: when only a proposal
   was accepted and another text is published, a reader sees "changed
   since acceptance" and a visitor "pending".
   The approval block says ``redacted: true``.
   The policy summary names no reviewer.

Revisions
   Content snapshots are addressed by digest and shared across
   spaces.
   ``get_revision`` is exempt from the visibility check; callers pass
   only digests taken from rows they can see.
   The diff endpoint answers only for digests related to the record,
   so it cannot be used to read arbitrary snapshots, and only to
   callers who read the space in full (see "Published level"
   above).

Sources
   Sources are listed to callers who read their space, with a coarse
   status.
   The problems of the last sync are returned only to the managers of
   the space and are ``null`` for others, because they can name servers
   and paths.
   The access token of a source is never returned.

Reviewing
   Needs the permission ``review`` in the space of the record.
   See :doc:`domain/approval` for the decision checks, including
   self-approval and its limits.

Known limits
   All spaces share one database login, so isolation between
   spaces is enforced by the application, not by the database.
   A cross-space link reveals that a link exists and which
   space it points to, except to a caller at the published level,
   whose placeholder for an inbound link names no space.
   ``/healthz`` tells everybody whether some sync has been waiting for
   a runner, as one value for all spaces.
   The names of the members and of the linked roles of a space are
   visible to all its members.

Untrusted content
-----------------

ADR files come from sources and CI and are untrusted.

Parsing
   YAML is loaded with ``yaml.safe_load``.
   Parsing never raises for content, and a file that fails anyway is
   skipped on its own, so a hostile file cannot stop a sync or affect
   other records.

Rendering
   Markdown is rendered with markdown-it-py and sanitized with nh3 at
   ingest (:py:obj:`app.services.ingest.render_markdown`):
   scripts, event handlers and unsafe URLs are removed and links get
   ``rel="noopener noreferrer"``.
   Only the stored, sanitized HTML is rendered with ``v-html``
   (``RecordDecisionCard.vue``, ``ErratumTextBlocks.vue``).
   A change to rendering must keep sanitization at ingest.

Size limits
   Push intake refuses bodies over 8 MiB and document content over
   1 MiB (413).
   Reviewer comments are limited to 2,000 characters.

Browser hardening
-----------------

The backend adds these headers to every response
(``SecurityHeadersMiddleware`` in ``backend/app/web.py``):

``Content-Security-Policy``
   ``default-src 'self'``, ``script-src 'self'``,
   ``style-src 'self' 'unsafe-inline'`` (Vuetify sets theme variables
   in inline ``style`` attributes),
   ``connect-src 'self'``, ``frame-src 'none'``,
   ``frame-ancestors 'none'``, ``base-uri 'none'``,
   ``form-action 'self'``.

``X-Content-Type-Options``
   ``nosniff``.

``Referrer-Policy``
   ``strict-origin-when-cross-origin``.

The browser never contacts the identity provider from JavaScript, so
the policy does not name it.

What the API answers depends on the session cookie or token, so
:class:`~app.http_headers.CacheHeadersMiddleware` also puts
``Cache-Control: no-store`` and ``Vary: Cookie, Authorization`` on
every response under ``/api/`` and ``/auth/``, errors included.
``/healthz``, ``/openapi.json``, the SPA and its assets keep their own
headers.
:class:`~app.nul_bytes.NulBytesMiddleware` sits inside it and answers
422 ``invalid_parameter`` for a NUL character in a path or a query
parameter, since PostgreSQL text cannot hold one; the answer carries
the cache headers.

Test users
----------

There is no way to sign in without an identity provider, not even in
development.
``task dev`` and ``task demo`` start one with test users, from
``deploy/demo``.
Its client secret, its passwords and the demo's encryption key are
public, so nothing in that folder may ever serve real data.

Secrets
-------

* ``ADRIANO_ENCRYPTION_KEY`` is not used directly.
  Each library gets a key derived from it (:mod:`app.keys`), so what
  one of them encrypted means nothing to the other.
* An access token that a manager enters with a source is stored
  encrypted.
  A token in the configuration of a runner never reaches Adriano: a
  source only names it, and the configuration says which spaces may use
  it and to which servers it may be sent.
* The built-in runner is a separate process with the same user and
  network as the web.
  It reads only from the servers that its configuration lists.
  Every manager of a space that may use a server can make it read
  everything there that needs no access token.
* Secrets never appear in log lines or error messages.

Audit integrity
---------------

``decision_event`` is append-only through database triggers
(see :doc:`domain/schema`).
They stop application bugs and ordinary mistakes,
not a table owner or superuser, who can disable or drop them.
Running the application as a database role that does not own the tables
and has no ``TRUNCATE`` or ``ALTER`` grant is the stronger mitigation.
Neither is cryptographic; a signed audit export is the deferred answer
(:doc:`domain/hashing`).

Known gaps
----------

* No rate limiting on push intake.
* A repeated ``delivery_id`` returns the earlier result without
  comparing the body; it is retry protection, not a content check.
* Sessions are not listed or revocable per user from the UI; deleting
  rows of ``turnstile_browser_session`` is the only lever.
* Roles are fixed at sign-in and when the access token is refreshed;
  a role change at the IdP applies at the next refresh or sign-in.
* Self-approval cannot be detected for records read from a source,
  because the runners deliver no author.
