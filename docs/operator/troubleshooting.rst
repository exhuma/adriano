Troubleshooting
===============

Start with the health endpoint and the log:

.. code-block:: sh

   curl -fsS https://adriano.example.com/healthz
   docker compose logs adriano

Each entry below gives the symptom, the likely cause and what to
check.

Start-up
--------

The container exits right after start (or restarts in a loop)
   *Cause:* a setting is invalid, or the database update failed.
   Adriano checks its settings when it starts and refuses to run with
   an invalid one.

   *Check:* the container log
   (``docker compose logs adriano``, or ``kubectl logs`` of the pod
   and of the ``migrate`` init container).
   The last lines name the setting:

   ``database_url  Field required``
      :envvar:`ADRIANO_DATABASE_URL` is not set.
      With Compose it comes from ``deploy/compose.defaults.env`` and
      ``.env``; check that both files are found next to
      ``docker-compose.yml``.
   ``database_url  URL scheme should be 'postgres', 'postgresql', ...``
      The address does not start with ``postgresql://``.
   ``sign-in is not configured; set ADRIANO_...``
      The web needs every setting the message names
      (:doc:`configuration`).
   ``ADRIANO_ENCRYPTION_KEY: ...``
      The value is not a valid key.
      Generate one with ``openssl rand -base64 32 | tr '+/' '-_'``.
   ``ADRIANO_RUNNER_CONFIG: ...``
      The configuration file of the built-in runner is missing or has
      a mistake, which the message names (:doc:`sources`).
   ``ADRIANO_STATIC_DIR=... has no index.html``
      :envvar:`ADRIANO_STATIC_DIR` points at a folder that is not the
      web UI.
      Unset it to use the folder built into the image.

   A failing schema update logs the database error and exits with
   code 2; see :doc:`upgrades`.
   Usually the database is unreachable, the credentials are wrong or
   the user lacks privileges.
   With Compose, ``docker compose ps -a`` shows whether ``db`` ever
   became healthy.

The container exits and the log names :envvar:`ADRIANO_EXTRA_CA_CERTS`
   *Cause:* a path in :envvar:`ADRIANO_EXTRA_CA_CERTS` does not exist
   in the container, cannot be read or holds no PEM certificate,
   or a folder in it has no ``*.pem`` or ``*.crt`` file.
   The ``migrate`` init container fails the same way when the path is
   not mounted there.

   *Check:* the volume is mounted in every container that runs
   Adriano, including the init container, and the message names the
   file to fix.

``/healthz`` answers 503
   *Cause:* the database is unreachable.

   *Check:* ``docker compose ps`` for the health of ``db``;
   the database address, user and password
   (:doc:`configuration`).

Sign-in and access
------------------

Signed-out visitors see the sign-in screen only
   *Cause:* no space is public, so there is nothing for an
   anonymous caller to read.
   This is how Adriano behaves until the managers of a space make it
   public (:ref:`space-permissions`).

   *Check:* ``curl https://<your Adriano address>/api/v1/me`` lists the
   public spaces.

A space does not show up for signed-out visitors
   *Cause:* it is not public, or the visitor sees something else
   than they expect: a signed-out visitor sees only the published ADRs
   and errata, never candidates, the Not indexed list or sources.

   *Check:* ``curl https://<your Adriano address>/api/v1/me`` lists the
   public spaces (``signed_in`` is ``false``).
   If the space is there but its ADRs are not, it has no published
   records yet: a manager looks at the Sources page.
   If a proxy or CDN sits in front, check it does not cache ``/api/``
   (:doc:`authentication`).

Nobody can sign in; the browser shows an error page of Adriano
   *Cause:* the provider cannot be reached, refuses the client, or
   names itself differently.

   *Check:* the container log (:doc:`health-and-logging`):
   ``Identity provider refused the client`` points at
   :envvar:`ADRIANO_OIDC_CLIENT_ID` and
   :envvar:`ADRIANO_OIDC_CLIENT_SECRET`,
   ``Identity provider has another issuer than configured`` at
   :envvar:`ADRIANO_OIDC_ISSUER`.

Sign-in at the provider works, but Adriano then refuses it
   *Cause:* Adriano does not accept the access token: its audience or
   issuer does not match, or it is not a JWT signed with RS256 or
   ES256.
   Or the user has none of the roles in
   :envvar:`ADRIANO_OIDC_SIGN_IN_ROLES`; the log then has the reason
   ``no required role``.

   *Check:* the container log says ``Token refused`` or
   ``Sign-in failed``.
   Decode an access token and compare ``aud`` with
   :envvar:`ADRIANO_OIDC_AUDIENCE` and ``iss`` with
   :envvar:`ADRIANO_OIDC_ISSUER`.

Requests answer 503 ``unavailable``
   *Cause:* Adriano cannot reach the identity provider's
   discovery document or signing keys.

   *Check:* network access from the Adriano container to
   :envvar:`ADRIANO_OIDC_ISSUER`; for an internal certificate
   authority, :envvar:`ADRIANO_EXTRA_CA_CERTS`.

Signed in, but the Sources page says "No access" (403)
   *Cause:* the user can read no space: they are a member of none,
   none is linked to one of their roles, and none is open to everybody
   who is signed in.

   *Check:* ``GET /api/v1/me`` lists the user's roles and spaces.
   If the roles are empty, they are not where
   :envvar:`ADRIANO_OIDC_ROLES_CLAIM` points.
   Otherwise a manager of a space lets the user in.

A record or page answers "not found" for a user who should see it
   *Cause:* the user may not read the space of the record.
   Adriano answers 404 for anything in such a space, exactly as for
   something that does not exist.

   *Check:* ``GET /api/v1/me``, which lists the spaces the user can
   read.

A space has no manager any more
   *Cause:* the last manager left the organisation, or a role that
   gave the permission is gone.

   *Check:* a holder of :envvar:`ADRIANO_OIDC_ADMIN_ROLES` appoints
   one on the page **Admin** (:doc:`/user/admin-page`).

Sign-in fails with a "redirect URI mismatch" at the provider
   *Cause:* Adriano builds the redirect address from the request's
   scheme and ``Host`` header.
   Behind a proxy that rewrites ``Host``, or that terminates TLS
   without being trusted, the address differs from the registered
   ``https://<address>/auth/callback``.

   *Check:* the proxy passes ``Host`` unchanged;
   :envvar:`ADRIANO_FORWARDED_ALLOW_IPS` includes the proxy so that
   ``X-Forwarded-Proto`` is honoured (``X-Forwarded-Host`` is
   ignored on purpose); the registered redirect URI matches exactly.

Sign-in loops back to the sign-in screen
   *Cause:* the browser does not keep the session cookie.
   The cookie is ``Secure`` and uses the ``__Host-`` prefix, so it is
   refused over plain HTTP (except ``http://localhost``) and when
   cookies are blocked.

   *Check:* the address in the browser starts with ``https://``;
   the browser accepts cookies for it; the proxy does not strip
   ``Set-Cookie`` headers.

A change in the web UI fails with 403 ``cross_site``
   *Cause:* the request lacked the ``X-CSRF-Protection`` header, or its
   ``Origin`` header differs from the address Adriano sees.
   A proxy that rewrites ``Host`` or hides the original scheme causes
   the second case.

   *Check:* the same proxy settings as for the redirect URI.
   Scripts cannot change anything; for reading, give them a token
   (:ref:`agents`).

Users are asked to sign in again (401 ``unauthorized``)
   *Cause:* the session ended: idle for
   :envvar:`ADRIANO_SESSION_IDLE_MINUTES`, older than
   :envvar:`ADRIANO_SESSION_MAX_HOURS`, signed out elsewhere, the
   provider refused to renew the access token, or
   :envvar:`ADRIANO_ENCRYPTION_KEY` changed.

   *Check:* this is normal at the limits.
   If it happens sooner, check the provider's session and refresh
   token lifetimes (rotation, ``offline_access``).

Sources and runners
-------------------

A manager finds the last sync of a source and its problems on the
Sources page.

A source waits for a runner
   *Cause:* no runner is running, or none of them can read this source:
   the runner that reads it needs its type, server, folder and token in
   its configuration, and permission for this space.
   ``/healthz`` shows ``runners: waiting``.

   *Check:* :envvar:`ADRIANO_BUILT_IN_RUNNER`; the list of runners of
   the space, which shows what each one offers and when it was last
   seen; whether the space accepts shared runners; the configuration of
   the runner (:doc:`sources`).

A sync fails with ``access_denied``
   *Cause:* the server refuses the token, or the repository does not
   exist or is not public.

   *Check:* the address of the source; the expiry date and the scopes
   of the token.

A sync fails with ``credential_refused``
   *Cause:* the configuration of the runner does not allow the token
   for this server.

   *Check:* ``hosts`` of the credential, and that an ``ssh://`` address
   uses a key and an ``https://`` address a token.

A sync fails with ``credential_missing``
   *Cause:* the environment variable or file that the configuration of
   the runner names for the token does not exist, or is empty.

   *Check:* the environment of the container, then recreate it.

A sync fails with ``credential_unreadable``
   *Cause:* :envvar:`ADRIANO_ENCRYPTION_KEY` is not the key with which
   the access token was stored.

   *Check:* that the key did not change by mistake.
   If it is lost, a manager enters the access token again.

A sync fails with a certificate verification error
   *Cause:* the server uses a certificate from an authority Adriano
   does not trust.

   *Check:* the certificate of the authority is in
   :envvar:`ADRIANO_EXTRA_CA_CERTS`, or in the ``ca_file`` of the
   runner's configuration.

A sync fails with ``folder_unreadable``
   *Cause:* the folder is not mounted, or the container's user (10001)
   may not read it.

A source shows "Problems"
   *Cause:* a file could not be indexed, or one of several projects
   could not be read.
   The other records are up to date.

   *Check:* the problems of the source; each names its project or
   file.
   The author has to correct a file (:doc:`not-indexed`).

Record pages say the content may be out of date
   *Cause:* the last sync of the source failed, or there was none for a
   long time.

   *Check:* the source on the Sources page.

A file is missing from the catalog
   *Cause:* the file is not indexed. Its name does not start with a
   date, or it is listed on the **Not indexed** page: it has no valid
   ``uuid``, its header is not valid YAML, another file already holds
   its UUID.

   *Check:* the **Not indexed** page, or the **Not indexed** count of
   the source on the Sources page.
   The entry names the reason.
   Fix the file and sync again; the entry clears by itself.
   See :doc:`not-indexed`.

A file appears on the Not indexed page with ``duplicate_uuid``
   *Cause:* another file of the same space already holds the same
   UUID.
   The file that was indexed first keeps it.
   The same UUID in another space is no conflict.
   This usually comes from copying a file without changing its
   ``uuid``.

   *Check:* the entry links to the record that holds the UUID.
   Give the copy a new UUID.

A moved file did not move its record
   *Cause:* the old file is still in the source, or the project could
   not be read completely, so the old file still holds the UUID; the
   new file is listed as a duplicate.

   *Check:* the problems of the source and the old location.
   Once a sync no longer finds the old file, it moves the record.

Approval
--------

A reviewer cannot decide
   *Cause:* they lack the permission ``review`` in the space; or the
   record's file is not valid UTF-8; or they are the recorded author
   and self-approval is off.

   *Check:* the members and roles of the space, and whether it lets
   authors approve their own work.

CI pushes
---------

Push answers 401 ``invalid_push_token``
   *Cause:* the token was deleted or is another one, or its source was
   removed.

   *Check:* the push tokens of the source; when in doubt, create a new
   one and replace the CI variable.

Push answers 403 ``project_out_of_scope``
   *Cause:* the source of the token does not read this project.

   *Check:* that the token belongs to the right source; for a new
   ``git`` or ``folder`` source, that it was synced once.

Push answers 409 ``duplicate_uuid``
   *Cause:* the ``adr_uuid`` is held by a published record, or by a
   candidate of the same ref, in another project or source.

   *Check:* that the file has its own UUID and that ``project`` is the
   project the record lives in.
   The refused push is listed on the **Not indexed** page.

All other push errors are listed in
:ref:`operator/ci-push:What the answer means`.
