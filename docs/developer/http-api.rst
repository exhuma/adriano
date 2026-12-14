HTTP API
========

The backend serves a JSON HTTP API under ``/api/v1``.
This page documents the API, rendered from the OpenAPI document that
the FastAPI application itself generates.
Narrative pages for the Python side live in :doc:`api/index`.

Conventions
-----------

Base path
   All catalog routes are below ``/api/v1``.
   ``/healthz`` is the only unversioned route and is public.

Authentication
   Routes come in three classes (:doc:`security`):

   * *Anonymous read* routes answer a ``GET`` or ``HEAD`` without a
     session cookie at the published level of the public namespaces:
     search, facets, a record, a candidate and the diff (which refuses
     with 401 or 403, see below).
   * *Session only* routes need the ``__Host-adriano-session``
     cookie, set by the sign-in flow below: the sources list, poll
     jobs and runners, Not indexed, and ``POST .../decisions``.
     A request without a session answers 401 before anything else.
   * *Push* routes take a push token (see below).

   ``GET /api/v1/me`` has none of these guards: it answers 200 with
   or without a session, whatever the caller sees.

   Requests with an unsafe method and a cookie also need the header
   ``X-Adriano-CSRF: 1``; an ``Origin`` header, if present, must match
   the request's own origin (403 ``csrf_failed`` otherwise).
   This check comes before the session lookup.
   An ``Authorization`` header is ignored on user routes.
   An unsafe request without a cookie, and any request with an unknown
   or ended session, answers 401.
   When an anonymous caller or a signed-in caller without a grant
   sees no namespace, the anonymous read routes answer 401 or 403
   ``permission_required``, while ``/api/v1/me`` answers 200.
   See :mod:`app.auth.deps`.
   Without any configured sign-in mechanism (:mod:`app.auth.status`),
   every ``/api/v1`` route answers 503.

Caching
   Every response under ``/api/`` and ``/auth/``, errors included,
   carries ``Cache-Control: no-store`` and ``Vary: Cookie``, because
   an answer depends on the cookie (:mod:`app.http_headers`).

Parameters
   A NUL character in a path or a query parameter answers 422
   ``invalid_parameter`` before any route runs
   (:mod:`app.nul_bytes`).

Namespaces
   An ADR is addressed by its namespace and UUID:
   ``/api/v1/ns/{namespace}/records/{adr_uuid}``, and for a candidate
   ``/api/v1/ns/{namespace}/records/{adr_uuid}/candidates/{ref}``;
   the diff and decision routes sit below the record path.
   ``GET /api/v1/records`` (search) and ``GET /api/v1/facets`` span
   every namespace the caller can read; ``namespace`` (repeatable) is
   a filter of search and of ``GET /api/v1/not-indexed``.
   Every object that points at a record carries its ``namespace``.
   ``GET /api/v1/me`` lists the namespaces the caller sees: the
   permissions and reviewer eligibility of each namespace the caller
   has a grant on, and the public namespaces without any
   (``permissions: []``, ``public: true``).
   For an anonymous caller it answers 200 with ``signed_in: false``,
   no identity and no roles.
   See :doc:`security` for the access model.

Hidden is not found
   A record, candidate, diff, Not indexed entry or registration in a
   namespace the caller cannot read, and any unknown namespace, answer
   404 with the same code and body as an object that does not exist.
   A caller who holds the needed permission on no namespace at all
   gets 403 ``permission_required``.
   For an anonymous caller, such a 404 carries the hint "sign in to
   see more", the same for a hidden and an unknown object.
   At the published level a record's approval block is ``redacted``:
   decision events carry null for the actor, the comment and the
   provenance, and ``freshness`` and ``provenance.source_url`` are
   null.
   The diff refuses an anonymous caller with 401 (detail: sign in to
   compare) and a signed-in caller without ``read`` with 403, before
   it looks the record up; the record's ``diff_available`` says
   whether the caller may compare.
   Registration errors (``config_error``, ``last_error``) are
   returned only for namespaces the caller operates and are ``null``
   otherwise.
   Poll jobs and runners are shown for the namespaces the caller can
   read or operate; a job of any other namespace, or of another
   namespace than the one in its address, answers 404
   ``job_not_found`` like an unknown job.

Poll jobs
   "Poll now" asks the namespace's ingest runner to poll; the web
   process never polls itself.
   ``POST /api/v1/ns/{namespace}/sources/jobs`` (``operate`` on the
   namespace; body ``{"source_id": ...}``, omitted or ``null`` for
   the whole namespace) answers 202 with the job and a ``Location``
   header naming ``/api/v1/ns/{namespace}/sources/jobs/{job_id}``.
   A pending job that already covers the request (the same
   registration, or the whole namespace) is answered the same way.
   It refuses with 503 ``config_unavailable`` when the catalog file
   was not loaded, 404 ``namespace_not_found`` for a namespace the
   caller can neither read nor operate (the same as for one that is
   not configured), 403 ``permission_required`` for a reader, 404
   ``source_not_found`` for a registration of another namespace, and
   409 ``not_pollable`` when nothing it names can be polled.
   A job goes ``pending``, ``running``, then ``done`` or ``failed``;
   its ``runner`` says whether a runner will run it (``ok``,
   ``stale`` or ``none``).
   A failed job's ``error`` is a code (``source_not_found``,
   ``not_pollable``, ``runner_lost`` or ``internal_error``) with a
   fixed message: why a registration cannot be polled is shown on the
   Sources page, to the namespace's operators only.
   ``GET /api/v1/sources/runners`` lists, per namespace, its runner
   (``ok``, ``stale``, ``none`` or ``stopped``) and its ten newest
   jobs.

Push tokens
   Candidate intake (``/api/v1/candidates``) is the exception.
   It accepts only the per-registration CI push token
   (``Authorization: Bearer``), never a session, and a push token
   grants no read access.
   The body names no namespace: the candidate lands in the namespace of
   the token's registration.
   See :mod:`app.auth.push`.

Errors
   Errors are JSON objects ``{"detail": "<message>"}``.
   Errors that carry a machine-readable reason add ``"code"``;
   recovery advice adds ``"hint"``, and some errors add further
   members, such as the ``issues`` list of a refused candidate.
   The status code of each error class is registered in
   :mod:`app.errors`.

Interactive docs
   A running instance serves Swagger UI at ``/api/docs`` and the raw
   OpenAPI document at ``/openapi.json``.
   Both are public and contain no catalog data.

Sign-in routes
   The backend, as OIDC client, serves these outside ``/api``
   (:mod:`app.routers.auth`); they win over the SPA fallback.

   ``GET /auth/login?return_to=<path>``
      Redirects to the provider (code, PKCE S256, state, nonce).
      ``return_to`` must be a relative path; anything else becomes
      ``/``.
      404 when OIDC is not configured.
   ``GET /auth/callback``
      Exchanges the code, validates the tokens, creates the session
      and sets the cookie.
      It answers a landing page that loads ``/auth/landing.js``, which
      navigates to the target (a ``SameSite=Strict`` cookie is not sent
      on the redirect chain from the provider).
      Failures answer a small HTML page with status 400.
   ``GET /auth/session``
      Always 200: ``{"authenticated": true, "expires_at": ...}`` or
      ``{"authenticated": false}``.
      It never refreshes tokens and needs no CSRF header.
   ``POST /auth/logout``
      Needs the CSRF header.
      Deletes the session, clears the cookie, revokes the refresh
      token (best effort) and returns ``{"end_session_url": ...}``.

The dev-only routes (``POST /auth/dev/login`` and
``GET /auth/dev/roles``) are mounted only when dev auth is enabled and
are therefore not part of the reference below.
``POST /auth/dev/login`` needs the CSRF header, takes the identity
fields of ``DevIdentity`` and answers 204 with a dev session cookie.

Endpoints
---------

The reference is generated at build time by ``docs/conf.py`` and
grouped by tag.

.. openapi:: ../_generated/openapi.json
   :group:
