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
   GitLab tokens and CI push tokens.

Who acts
   Anonymous visitors (browser, no cookie), who read the public
   namespaces at the published level (``GET`` and ``HEAD`` only),
   readers and reviewers (browser, session cookie),
   operators (session with ``operate``),
   agents (bearer token of a user, read only),
   CI pipelines (push token),
   and anyone on the network who can reach the frontend.
   An anonymous caller is an ordinary actor with no principal:
   :class:`~app.auth.deps.Caller` holds ``principal=None``, and its
   access lists the public namespaces as published
   (:doc:`decisions/0028-public-namespaces`).

Trust boundaries
   The browser, CI and the sources are untrusted input.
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
     push["push-token check<br/>app.auth.push"]
     bearer{"Authorization<br/>header?"}
     agent["agent<br/>acts for its owner"]
     cookie{"session cookie?"}
     anonymous["anonymous caller<br/>public namespaces only"]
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
     intake -- "no" --> bearer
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
   <https://github.com/exhuma/turnstile/blob/v0.1.0/docs/sign-in.md>`_
   describes how.
   Adriano hands it the settings (:mod:`app.auth.sign_in`), asks it who
   sends a request and decides what they may do (:mod:`app.auth.deps`,
   :mod:`app.auth.access`).
   The web does not start with an incomplete configuration.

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
   id), sessions with their claims and provider tokens, encrypted
   with ``ADRIANO_ENCRYPTION_KEY``, and hashes of the agent tokens.
   The browser holds only an opaque ``__Host-`` cookie.
   Changing the key makes every stored session unreadable, which ends
   them.

Push tokens (CI)
   Per-registration shared secrets, resolved at startup from the env
   var names in ``push_tokens_env``.
   :mod:`app.auth.push` hashes both sides with SHA-256 and compares with
   ``hmac.compare_digest``, checking every configured token without an
   early exit, so neither content nor length leaks through timing.
   A push token authorizes writing candidates to its own registration
   and nothing else; intake refuses sessions, and every other route
   answers 401 to a push token.
   Push requests carry no cookie and are exempt from the CSRF check.
   Intake authenticates *before* it parses the body, so an
   unauthenticated caller learns nothing about registrations or the
   expected shape.

Frontend
   The SPA holds no tokens and talks only to its own origin.
   A page reload restores the session from the cookie.

Authorization
-------------

Namespaces
   The catalog is divided into namespaces
   (:doc:`decisions/0027-namespaces`).
   An ADR is identified by ``(namespace, uuid)``, and every
   registration belongs to exactly one namespace.
   Nothing is visible without a grant, except what a public
   namespace publishes.

Grants
   ``read`` and ``operate`` are granted to IdP roles per namespace,
   by the top-level ``access`` block (every namespace) and the
   ``access`` block of a namespace (``catalog.yaml``,
   :mod:`app.config_access`).
   A missing or invalid block grants nothing (deny by default).
   ``operate`` does not imply ``read``.
   The pseudo-role ``adriano:signed-in`` grants a permission to every
   signed-in caller and never matches an anonymous one.
   :func:`app.auth.access.caller_access` turns a caller's roles into a
   :class:`~app.auth.access.CallerAccess`: the namespaces the caller
   can read and operate, and the public namespaces it cannot read
   (``published``).

Published level
   A namespace with ``public: true`` in its own ``access`` block
   (an error at the top level) is visible to every caller who cannot
   read it, anonymous or not, at the *published level*
   (:attr:`Visibility.published
   <app.domain.visibility.Visibility.published>`).
   At that level a caller sees the published rows of ADRs and errata,
   their links and their approval outcomes.
   It never sees candidates, Not indexed entries, registrations,
   source state and location (``freshness`` and the provenance's
   ``source_url`` are null) or what authors did not publish: the
   actor, comment and provenance of a decision.
   What a published ADR's frontmatter names, such as ``signed-off-by``
   or an erratum's ``reported_by``, is published content and stays.
   Deciding and comparing revisions need ``read``
   (:meth:`~app.auth.access.CallerAccess.can_read`):
   an anonymous caller gets 401 for a diff, a signed-in one 403, and
   both before the record is looked up, so the answer is the same for
   every UUID of the namespace.
   The record detail tells the UI whether a diff is available
   (``diff_available``).

Route classes
   Every ``/api/v1`` route but ``/api/v1/me`` has one of three classes,
   and a guard that enforces it (:mod:`app.auth.deps`):

   * *Anonymous read*: :func:`~app.auth.deps.require_visible`.
     Anonymous callers pass when they see at least one namespace; a
     caller who sees nothing gets 401 (anonymous) or 403
     ``permission_required`` (signed in).
     Search, facets, and the record, candidate and diff routes.
   * *Session only*: :func:`~app.auth.deps.require_session`, or
     :func:`~app.auth.deps.require_any` which builds on it and then
     needs ``read`` or ``operate`` on some namespace (403
     ``permission_required``).
     An anonymous caller gets 401 before anything else.
     Sources, poll jobs and runners, Not indexed, and recording a
     decision.
   * *Push*: the push-token check, no session.

   ``/api/v1/me`` has no guard: it depends only on
   :func:`~app.auth.deps.get_caller` and answers 200 whatever the
   caller sees, with ``signed_in: false`` without a session cookie.
   Only the session check that every route shares refuses it: an
   expired or unknown cookie answers 401.

   The grant on the addressed object's namespace is enforced in the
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
   :attr:`~app.auth.access.CallerAccess.sources_visibility`,
   :attr:`~app.auth.access.CallerAccess.read_visibility`) and
   never build one themselves.
   Only system callers (ingest, polls, push intake, seeding, the CLI)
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
   A record, candidate, diff, registration or Not indexed entry the
   caller cannot read answers 404 with the same code and body as one
   that does not exist, as does an unknown namespace in a path.
   An answer must never tell the two apart.
   For an anonymous caller, every such 404 carries the same hint,
   "sign in to see more", whether the object is hidden or unknown
   (:func:`app.errors.mark_anonymous`, set where the caller is
   authenticated).
   Signed-in callers get no hint.

Hidden linkers
   A hidden ADR in a configured namespace that updates or obsoletes a
   visible one changes the visible one's display status, because
   hiding it would show a replaced decision as current.
   The storage returns such a linker **redacted in SQL**
   (:mod:`app.storage.postgres.record_listings`): only its namespace,
   which link type it holds and its draft flag leave the database.
   It comes back as a :class:`~app.domain.relationships.HiddenLink`,
   apart from the record summaries, so no link can resolve to it.
   The page shows it as a placeholder naming the namespace, except to
   a caller who sees the viewed record only at the published level:
   its placeholder carries no namespace, so a hidden namespace is not
   named (decision 0028).
   A published linker of a public namespace is not hidden: it is a
   visible row.
   A draft linker is dormant and not listed at all.
   The storage does not know the configuration, so it also returns
   linkers of namespaces that are no longer configured.
   Rows of such a namespace are invisible to everyone: these linkers
   change nothing and are not listed, for every reader including
   administrators
   (:meth:`LinkScope.admits
   <app.domain.relationships.LinkScope.admits>`).
   An outbound link into a namespace the reader cannot read is a
   placeholder too, whether that namespace is configured or not.
   It is never resolved and never reported missing, so it reveals
   neither whether the target exists nor whether the namespace does;
   only a reader of every configured namespace gets the
   ``unknown_namespace`` issue.
   The published level does not count as reading, or the issue would
   tell an anonymous caller whether a hidden namespace exists.

Decisions at the published level
   The decision events of a public namespace's published ADRs leave
   the database with ``actor_*``, ``comment`` and ``provenance`` set to
   null: the reads select them through
   :func:`~app.storage.postgres.visibility_sql.shown_if`, a ``CASE``
   on :func:`~app.storage.postgres.visibility_sql.fully_visible`
   (:mod:`app.storage.postgres.events`), the same way hidden linkers
   are redacted.
   The decisions of an ADR that is only proposed stay hidden with it
   (:func:`~app.storage.postgres.visibility_sql.decisions_visible`).
   The approval state is derived exactly as for readers, because
   the outcome and the digest are public; the approval block says
   ``redacted: true``.
   The policy summary names no reviewer, neither user nor role.

Revisions
   Content snapshots are addressed by digest and shared across
   namespaces.
   ``get_revision`` is exempt from the visibility check; callers pass
   only digests taken from rows they can see.
   The diff endpoint answers only for digests related to the record,
   so it cannot be used to read arbitrary snapshots, and only to
   callers who read the namespace in full (see "Published level"
   above).

Sources
   Registrations are listed to callers who read or operate their
   namespace; ``config_error``, ``last_error`` and poll problems are
   returned only for namespaces the caller operates, and are ``null``
   otherwise.
   The web never polls: ``POST /api/v1/ns/{namespace}/sources/jobs``
   only queues a poll job for the namespace's ingest runner.
   It answers 404 when the caller can neither read nor operate the
   namespace, the same as for an unknown one, and 403 when they can
   only read it; a job of a namespace the caller can neither read nor
   operate answers 404 like an unknown job.
   The runner checks the job against its own registration sync.
   A job's ``outcome`` holds statuses only and its ``error`` a code
   with a fixed message, never a registration's configuration error:
   everyone who reads the namespace sees its jobs.
   Pushes act only on the configuration of a successful registration
   sync, which keeps each registration in the namespace it was stored
   with; until one has succeeded they answer 503
   ``registrations_not_synced``.
   The next push retries a failed sync, and so does the next restart
   (:class:`~app.composition.CatalogState`).

Reviewing
   Not a permission.
   Eligibility comes only from the approval policy of the record's
   namespace (by role), and deciding needs
   ``read`` on that namespace as well; ``read`` never implies
   eligibility.
   See :doc:`domain/approval` for the decision checks, including
   self-approval and its limits.

Known limits
   All registrations share one database login, so isolation between
   namespaces is enforced by the application, not by the database.
   A cross-namespace link reveals that a link exists and which
   namespace it points to, except to a caller at the published level,
   whose placeholder for an inbound link names no namespace.
   ``/api/v1/me`` and ``/healthz`` together tell an anonymous visitor
   how many namespaces are configured and which are public, so how
   many are private, but not their ids.
   ``/healthz`` also tells whether the ingest runners are live, as one
   value for all namespaces.

Untrusted content
-----------------

ADR files come from sources and CI and are untrusted.

Parsing
   YAML is loaded with ``yaml.safe_load``.
   Parsing never raises for content, so a hostile file cannot stop a
   poll or affect other records.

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

There is no way to sign in without an identity provider, in development
neither.
``task dev`` and ``task demo`` start one with test users, from
``deploy/demo``.
Its client secret, its passwords and the demo's encryption key are
public, so nothing in that folder may ever serve real data.

Secrets
-------

* ``catalog.yaml`` holds env var **names** (``token_env``,
  ``push_tokens_env``), never values.
  Push tokens are resolved once at startup by :mod:`app.composition`
  and held as ``pydantic.SecretStr``.
  A GitLab token is read by the runner of its namespace when it opens
  an adapter, never when the catalog loads; a missing or empty value
  is the poll problem ``token_env_missing``.
* The web process loads the catalog without adapter openers
  (:func:`app.composition.start_catalog`): it never opens a source and
  never reads a source token.
  Only the ingest runners and ``adriano poll`` do, each for its own
  namespace: they keep the adapter openers of their namespace's
  registrations only, and no push tokens
  (:func:`app.runner_composition.load_runner_catalog`), even when
  another namespace's secrets are in their environment.
* Secrets never appear in log lines, error messages, stored
  ``config`` JSON or ``intake_run`` rows;
  secret-looking keys in ``config`` are redacted defensively.
* The GitLab token is sent only in the ``PRIVATE-TOKEN`` header,
  over HTTPS with certificate verification, without following
  redirects; pagination links outside the API root are refused,
  so the token is never sent to another origin.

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

* No rate limiting on push intake; every request, including refused
  ones, writes an ``intake_run`` row.
* A repeated ``delivery_id`` returns the earlier result without
  comparing the body; it is retry protection, not a content check.
* Sessions are not listed or revocable per user from the UI; deleting
  rows of ``turnstile_browser_session`` is the only lever.
* The routes for agent tokens have no page in the web UI.
* Roles are fixed at sign-in and when the access token is refreshed;
  a role change at the IdP applies at the next refresh or sign-in.
* Self-approval cannot be detected for polled records, which have no
  author.
