0028: Public namespaces and a grant for every signed-in user
============================================================

:Status: Accepted; amends :doc:`0022-backend-for-frontend-session` and
   :doc:`0027-namespaces`.
:Date: 2026-12-13

Context
-------

Since :doc:`0022-backend-for-frontend-session` every ``/api/v1`` user
route needs a session,
and since :doc:`0027-namespaces` nothing is visible without a grant.
Some groups want their decisions read by people who have no account,
or by everyone in the company:
an open project, or a platform team whose ADRs other teams follow.
For them, the only option was a role that every user holds,
and signed-out visitors still saw nothing.

Showing more must not weaken what 0027 hides.
Candidates, rejected files, source errors and the people who review
stay internal, even in a namespace that is open to read.

Decision
--------

A namespace can be public.
Everybody sees its published records; nothing else of it.

* **Configuration.**
  ``namespaces[].access.public: true`` makes a namespace public.
  Only a namespace's own ``access`` block may set it.
  In the top-level ``access`` block ``public`` is an error that says
  to set it per namespace, and it is ignored.
* **Published level.**
  A public namespace is visible at the published level to every caller
  who cannot read it:
  its published ADRs and errata, their links and their approval
  outcomes.
  Candidates, the Not indexed list, source registrations, their errors,
  and the names and comments of reviewers stay hidden.
  The storage reads already filter at this level (``published`` in the
  caller's visibility, :doc:`0027-namespaces`).
  The caller's access lists the public namespaces it cannot read,
  and its catalog reads see them at the published level.
  Listing registrations and deciding keep their own visibilities,
  which never include this level.
* **Anonymous callers.**
  A ``GET`` or ``HEAD`` request without a session cookie is anonymous.
  It reads the public namespaces at the published level.
  Every other request without a session,
  and every request with an expired or invalid cookie,
  still answers 401, so the web UI can sign in again.
  The CSRF check is unchanged.
* **Signed in without a grant.**
  A signed-in user without a grant on a public namespace sees it at the
  published level too.
* **Nothing visible.**
  When a caller sees no namespace at all, the read routes answer as
  before: 401 ``not_authenticated`` for an anonymous caller and 403
  ``permission_required`` for a signed-in one.
  Without a public namespace, signed-out visitors get exactly what
  they got before.
* **Session-only routes.**
  The sources list and both poll triggers, the Not indexed list and
  entry, and recording a decision answer 401 to an anonymous caller
  before anything else.
  Push intake keeps its push tokens (:doc:`0012-push-tokens`).
* **Any signed-in user.**
  The pseudo-role ``adriano:signed-in`` in a ``read`` or ``operate``
  list grants the permission to every signed-in user.
  It never matches an anonymous caller.
  ``check-config`` warns when it appears in ``operate``.
* **Decisions at the published level.**
  Decision events are returned with their actor, comment and provenance
  set to null.
  The redaction happens in SQL, like that of hidden linkers.
  The approval block of the record says it is redacted.
  The approval state is derived exactly as for readers:
  the outcome is public, who decided and why are not.
  Nobody decides at the published level; deciding needs ``read``.
* **The policy summary** of a record at the published level names no
  reviewer, neither a user nor a role.
* **No diff at the published level.**
  An anonymous caller gets 401 ``not_authenticated`` with a detail
  that says to sign in to compare.
  A signed-in caller who sees the namespace only at the published level
  gets 403 ``permission_required``.
  The record detail says whether a diff is available to the caller.
* **Hidden looks like missing, for anonymous callers too.**
  Every 404 an anonymous caller can get for an unknown or hidden object
  carries the hint "sign in to see more".
  It is the same, byte for byte, for both.
* **Who am I.**
  ``GET /api/v1/me`` answers anonymous callers too, with
  ``signed_in: false``, no identity and no roles.
  Its namespaces are the public ones, without permissions and without
  reviewer eligibility.
  A signed-in caller gets ``signed_in: true``,
  and the public namespaces it has no grant on are listed the same way.
  Each namespace says whether it is public.
* **No caching.**
  Every response under ``/api/`` and ``/auth/``, errors included,
  carries ``Cache-Control: no-store`` and ``Vary: Cookie``.

Rejected alternatives:

* A separate public API.
  Two sets of routes would have to stay in step,
  and every access rule would be written twice.
  The visibility levels already filter every read in SQL.
* Publishing static HTML.
  It would need a build after every poll and every decision,
  lose search and the links between namespaces,
  and keep serving what the catalog has stopped showing until the next
  build.
* ``public`` in the top-level ``access`` block.
  One line, or one typo, would open every namespace,
  including those added later.

Consequences
------------

* Answers under ``/api/`` and ``/auth/`` now depend on whether a cookie
  was sent.
  ``Cache-Control: no-store`` and ``Vary: Cookie`` keep a shared cache
  from serving one caller's answer to another,
  and a browser from keeping a signed-in answer after sign-out.
  The API gives up HTTP caching altogether.
* An IdP role literally named ``adriano:signed-in`` cannot be told
  apart from the pseudo-role.
  A grant meant for that role goes to every signed-in user.
* Anonymous callers can learn the ids and titles of the public
  namespaces through ``/me``.
  The web UI needs them to offer the namespace filter.
* Signed-out visitors see that an ADR was accepted or rejected,
  and when, but never by whom or why.
* A public namespace without a ``read`` grant has no reviewer who can
  decide, because deciding needs ``read``.
* The access rules now have three kinds of routes:
  anonymous read, session only, and push.
  A test classifies every route, so a new one cannot be added without
  choosing.
