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
   Routes come in four classes (:doc:`security`):

   * *Anonymous read* routes answer a ``GET`` or ``HEAD`` without
     credentials at the published level of the public spaces:
     search, facets, a record, a candidate and the diff (which refuses
     with 401 or 403, see below).
   * *Session only* routes need a signed-in caller: the sources list
     and Not indexed.
     A person has the ``__Host-adriano-session`` cookie, set by the
     sign-in flow below; an agent sends ``Authorization: Bearer
     <token>``.
     A request without either answers 401 before anything else.
   * *Person only* routes refuse agents, too (403 ``forbidden``):
     recording a decision and everything that manages a space.
   * *Push* routes take a push token (see below).

   ``GET /api/v1/me`` has none of these guards: it answers 200 with
   or without credentials, whatever the caller sees.

   Requests with an unsafe method and a cookie also need the header
   ``X-CSRF-Protection: 1``; an ``Origin`` header, if present, must match
   the request's own origin (403 ``cross_site`` otherwise).
   This check comes before the session lookup.
   An unknown or ended session and an invalid token answer 401
   ``unauthorized`` on every route.
   When an anonymous caller or a signed-in caller without a permission
   sees no space, the anonymous read routes answer 401 or 403
   ``permission_required``, while ``/api/v1/me`` answers 200.
   See :mod:`app.auth.deps`.

Caching
   Every response under ``/api/`` and ``/auth/``, errors included,
   carries ``Cache-Control: no-store`` and
   ``Vary: Cookie, Authorization``, because an answer depends on the
   caller (:mod:`app.http_headers`).

Parameters
   A NUL character in a path or a query parameter answers 422
   ``invalid_parameter`` before any route runs
   (:mod:`app.nul_bytes`).

Spaces
   An ADR is addressed by its space and UUID:
   ``/api/v1/spaces/{space}/records/{adr_uuid}``, and for a candidate
   ``/api/v1/spaces/{space}/records/{adr_uuid}/candidates/{ref}``;
   the diff and decision routes sit below the record path.
   ``GET /api/v1/records`` (search) and ``GET /api/v1/facets`` span
   every space the caller can read; ``space`` (repeatable) is
   a filter of search and of ``GET /api/v1/not-indexed``.
   Every object that points at a record carries its ``space``.
   ``GET /api/v1/me`` lists the spaces the caller sees, with the
   caller's permissions, reviewer eligibility and the settings of each.
   A public space the caller can't read has ``permissions: []``.
   For an anonymous caller it answers 200 with ``signed_in: false``,
   no identity and no roles.
   See :doc:`security` for the access model.

Hidden is not found
   A record, candidate, diff, Not indexed entry or source in a
   space the caller cannot read, and any unknown space, answer
   404 with the same code and body as an object that does not exist.
   A caller who holds the needed permission on no space at all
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
   The problems of a source are returned only to the managers of its
   space and are ``null`` otherwise.

Managing spaces
   Everything about a space is below ``/api/v1/spaces/{space}``: its
   settings, ``members``, ``roles`` (roles of the identity provider
   that the space links to permissions), ``invitations``, ``sources``
   with their ``push-tokens``, and ``runners``.
   ``PUT`` replaces the whole object, and ``DELETE`` answers 204 also
   when there is nothing left to delete.
   Without ``manage`` in the space the answer is 403 ``forbidden``, and
   404 for somebody who is not a member.
   Members may read the lists of members and linked roles.
   ``/api/v1/runners`` manages the shared runners, and
   ``POST /api/v1/spaces/{space}/managers`` appoints a manager; both
   are for administrators.

Secrets shown once
   Creating an invitation, a push token or a runner answers with its
   ``token``; no later answer contains it.
   The access token of a source is never returned: ``credential`` names
   its kind only.
   ``PUT`` of a source with ``credential: null`` keeps it.

Syncs
   ``POST /api/v1/spaces/{space}/sources/{source_id}/sync`` asks for a
   sync and answers 204; a runner does it.
   ``GET /api/v1/sources`` shows for every source of the readable
   spaces what is going on (``activity``: ``idle``, ``queued`` or
   ``running``; ``waiting_for_runner``) and how the last sync ended
   (``last_status``, ``last_success_at``, ``stale``).

Push tokens
   Candidate intake (``/api/v1/candidates``) is the exception.
   It accepts only a push token of a source
   (``Authorization: Bearer``), never a session, and a push token
   grants no read access.
   The body names no space: the candidate lands in the space of
   the token's source.
   See :mod:`app.services.intake`.

Runners
   ``/api/runner`` is the interface for runners of the library
   ``purveyor``, with its own tokens and its own error format; it is
   not part of the OpenAPI document.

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
   The library ``turnstile`` serves these outside ``/api``; they win
   over the SPA fallback.
   Their errors have the same form as those of ``/api``.

   ``GET /auth/login?return_to=<path>``
      Redirects to the provider.
      ``return_to`` must be a path of Adriano; anything else becomes
      ``/``.
   ``GET /auth/callback``
      Creates the session, sets the cookie and answers a landing page
      that navigates to the target (a ``SameSite=Strict`` cookie is not
      sent on the redirect chain from the provider).
      Failures answer a small HTML page.
   ``GET /auth/session``
      Always 200: ``signed_in``, and for a signed-in user ``id``,
      ``name``, ``is_admin`` and ``expires_at``.
      It never refreshes tokens.
   ``POST /auth/logout``
      Needs the CSRF header.
      Ends the session, revokes the refresh token (best effort) and
      returns ``{"sign_out_url": ...}``, the provider's page to sign
      out there, or ``null`` if it has none.
   ``GET``, ``POST /auth/tokens`` and ``DELETE /auth/tokens/{token_id}``
      List, create and delete the caller's agent tokens.
      They need a person.
      ``POST`` takes ``{"name": "laptop"}``; only its answer contains
      the token.
      An administrator lists those of all users with
      ``?everyone=true`` and can delete them.

Endpoints
---------

The reference is generated at build time by ``docs/conf.py`` and
grouped by tag.

.. openapi:: ../_generated/openapi.json
   :group:
