Troubleshooting
===============

Start with two commands; they explain most problems:

.. code-block:: sh

   curl -fsS https://adriano.example.com/healthz
   docker compose run --rm --no-deps adriano adriano check-config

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
   ``ADRIANO_OIDC_AUTHORITY must look like https://host[:port][/path]``
      The authority has a query, fragment, user name, password,
      quotes or spaces.
      Use the plain base URL of the identity provider.
   ``ADRIANO_OIDC_AUTHORITY and ADRIANO_OIDC_CLIENT_ID must be set together``
      Set the missing one, or unset both.
      Without both, the web UI cannot sign anyone in.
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
   ``adriano check-config`` lists the certificates it added.

``/healthz`` answers 503
   *Cause:* the database is unreachable.

   *Check:* ``docker compose ps`` for the health of ``db``;
   the database address, user and password
   (:doc:`configuration`).

Pushes answer 503 ``registrations_not_synced``
   *Cause:* ``/healthz`` shows ``registrations: failed`` (the database
   was unreachable when Adriano started) or ``registrations: skipped``
   (the catalog file could not be loaded).
   Adriano refuses CI pushes until it has stored the sources of the
   catalog file.
   After ``failed``, the next push tries again, at most every 30
   seconds, and goes through once the database is reachable; a
   restart tries again too.
   After ``skipped``, only a restart reads the file again; until then
   **Poll now** answers 503 ``config_unavailable`` as well.
   The ingest runners and ``adriano poll`` are not affected: they
   store the sources of their namespace themselves.

   *Check:* ``/healthz`` answers 200 (the database is reachable).
   For ``failed``, restart the container, or wait for the next CI
   push; then ``/healthz`` shows ``registrations: synced``.
   For ``skipped``, fix the file until ``adriano check-config`` loads
   it, restart the container and check that ``/healthz`` shows
   ``registrations: synced``.

``/healthz`` shows ``config: missing``
   *Cause:* the catalog file is not where Adriano expects it.

   *Check:* :envvar:`ADRIANO_CATALOG_FILE_HOST` points at an existing
   file on the Docker host; recreate the container after fixing it.

The catalog shows the sample records instead of yours
   *Cause:* :envvar:`ADRIANO_CATALOG_FILE_HOST` is unset, so the demo
   catalog is used.

   *Check:* set it in ``.env`` and recreate the container.
   Records already indexed from the samples stay in the catalog
   (removed registrations are only disabled).
   If this happened before going live, start over with an empty
   database: ``docker compose down -v`` deletes **all** data.

Sign-in and access
------------------

Signed-out visitors see the sign-in screen only
   *Cause:* no namespace is public, so there is nothing for an
   anonymous caller to read.
   This is how Adriano behaves until you mark one
   (:ref:`catalog-public`).

   *Check:* ``adriano check-config`` prints ``public=true`` for the
   namespaces that are public.

A namespace does not show up for signed-out visitors
   *Cause:* it is not public, or the visitor sees something else
   than they expect: a signed-out visitor sees only the published ADRs
   and errata, never candidates, the Not indexed list or sources.
   ``public`` in the top-level ``access`` block is an error and opens
   nothing.

   *Check:* ``check-config`` for ``public=true`` on that namespace;
   ``curl https://<your Adriano address>/api/v1/me`` lists the public
   namespaces the server knows (``signed_in`` is ``false``).
   If the namespace is there but its ADRs are not, no registration has
   published records in it yet: look at the Sources page as an
   operator.
   If you changed the file, restart the container.
   If a proxy or CDN sits in front, check it does not cache ``/api/``
   (:doc:`authentication`).

Nobody can sign in; the UI says no identity provider is configured
   *Cause:* ``/healthz`` reports ``auth: unconfigured``.

   *Check:* set :envvar:`ADRIANO_OIDC_AUTHORITY` (and
   :envvar:`ADRIANO_OIDC_CLIENT_ID` for the web UI), then recreate
   the container.

The sign-in page offers no way to sign in
   *Cause:* :envvar:`ADRIANO_OIDC_CLIENT_ID` is not set.

   *Check:* set it and recreate the container.

Sign-in at the provider works, but the UI then fails or loops
   *Cause:* the redirect URI is not registered at the provider, or the
   browser blocks the provider's endpoints.

   *Check:* the provider registers
   ``https://<your Adriano address>/auth/callback`` exactly;
   the provider's token and key endpoints share the origin of
   :envvar:`ADRIANO_OIDC_AUTHORITY`;
   the browser console for blocked requests.

Every request answers 401 ``invalid_token``
   *Cause:* the token's audience or issuer does not match, or it is
   not signed with RS256.

   *Check:* decode an access token and compare ``aud`` with
   :envvar:`ADRIANO_OIDC_AUDIENCE` and ``iss`` with the provider's
   issuer (or :envvar:`ADRIANO_OIDC_ISSUER`).

Requests answer 503 ``auth_unavailable``
   *Cause:* Adriano cannot reach the identity provider's
   discovery document or signing keys.

   *Check:* network access from the Adriano container to
   :envvar:`ADRIANO_OIDC_AUTHORITY`; for an internal certificate
   authority, :envvar:`ADRIANO_EXTRA_CA_CERTS` (or, on a
   non-production instance only, :envvar:`ADRIANO_TLS_VERIFY`).

Signed in, but every page says "permission required" (403)
   *Cause:* none of the user's roles grants ``read`` on any
   namespace, or the roles are not where
   :envvar:`ADRIANO_OIDC_ROLES_CLAIM` points.

   *Check:* ``check-config`` lists the roles granted per namespace;
   decode an access token and find the role list.

A record or page answers "not found" for a user who should see it
   *Cause:* the user's roles do not grant ``read`` on the record's
   namespace.
   Adriano answers 404 for anything in a namespace the caller cannot
   read, exactly as for something that does not exist.

   *Check:* the roles under the namespace in ``check-config``, and
   ``GET /api/v1/me``, which lists the namespaces the user has a grant
   on.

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

A change in the web UI fails with 403 ``csrf_failed``
   *Cause:* the request lacked the ``X-Adriano-CSRF`` header, or its
   ``Origin`` header differs from the address Adriano sees.
   A proxy that rewrites ``Host`` or hides the original scheme causes
   the second case.

   *Check:* the same proxy settings as for the redirect URI.
   Scripts that call the API must sign in through the browser flow
   and send the header; the API accepts no bearer tokens for users.

Users are asked to sign in again (401 ``session_expired``)
   *Cause:* the session ended: idle for
   :envvar:`ADRIANO_SESSION_IDLE_MINUTES`, older than
   :envvar:`ADRIANO_SESSION_MAX_HOURS`, signed out elsewhere, the
   provider refused to renew the access token, or
   :envvar:`ADRIANO_SESSION_KEY` changed.

   *Check:* this is normal at the limits.
   If it happens sooner, check the provider's session and refresh
   token lifetimes (rotation, ``offline_access``).

The container exits at start-up naming ``ADRIANO_SESSION_KEY``
   *Cause:* OIDC or the development sign-in is enabled and the key is
   missing, or it is not a Fernet key.
   :envvar:`ADRIANO_OIDC_CLIENT_SECRET` is required with OIDC too.

   *Check:* generate a key with
   ``python -c "from cryptography.fernet import Fernet;
   print(Fernet.generate_key().decode())"`` and set it.

``/healthz`` shows ``auth: dev`` or ``auth: oidc+dev``
   *Cause:* :envvar:`ADRIANO_DEV_SHARED_SECRET` is set.

   *Check:* remove it at once; see
   :ref:`verify-dev-auth-off`.

Sources and polls
-----------------

A source shows "Disabled" with a configuration problem
   *Cause:* its catalog entry is invalid.

   *Check:* ``check-config`` prints the exact problem.
   Fix it, then restart the web and the runner of its namespace.

Poll now stays queued and the Sources page says no runner is checked in
   *Cause:* the namespace's ingest runner is not running, is stuck, or
   cannot reach the database.
   The request is not lost; it runs as soon as a runner starts.

   *Check:* the runner's state on the Sources page (stopped, not
   responding, none) and ``runners`` in ``/healthz``; then the
   runner's container (``docker compose ps``, ``kubectl get pods``)
   and its log.
   Start or restart it (:doc:`polling`).

A runner exits with code 2
   *Cause:* the catalog file did not load, or the namespace is not
   in it (for example it was removed or renamed).

   *Check:* its log names which, and ``adriano check-config
   --namespace <id>`` repeats it.
   A namespace removed from the file has no runner; remove the
   runner too.

A runner exits with code 1 or restarts repeatedly
   *Cause:* it lost its database connection, or the connection goes
   through a pooler in transaction mode, which breaks the lock and the
   notification the runner relies on; or its loop got stuck (a
   critical ``runner loop is stuck`` message), for example on a
   database that does not answer.

   *Check:* its log, and that its database address reaches PostgreSQL
   directly or through a pooler in session mode.

A job ends ``failed`` with ``runner_lost``
   *Cause:* the runner stopped or died while it ran the job, or one
   poll ran longer than 30 minutes and the runner exited (its log has
   a critical ``runner loop is stuck`` message) and was restarted.

   *Check:* the stop timeout of the runner (a poll longer than it is
   killed) and the runner's log.
   Poll again.

A poll ends ``failed`` with the problem ``token_env_missing``
   *Cause:* the environment variable named by the source's
   ``token_env`` is not set, or is empty, in the environment of the
   namespace's runner.
   The source stays enabled and push intake keeps working.

   *Check:* ``adriano check-config --namespace <id>`` lists the
   variables the namespace needs and marks each ``set`` or
   ``NOT SET`` (names only, never values); run it in the runner's
   container.
   Set the variable in the runner's environment (not the web's),
   restart the runner, then poll again.

A poll ends ``failed``
   *Cause:* the source could not be listed:

   - GitLab sources: GitLab unreachable, or the token expired or
     lacking access (401/403).
   - Folder sources: the folder ``root`` missing or unreadable.

   *Check:* the problem shown on the Sources page or, for a namespace
   without a running runner, printed by
   ``adriano poll --namespace <namespace> --source <id>``.
   Previously indexed records are kept; poll again after fixing it.

A poll ends ``failed`` with a certificate verification error
   *Cause:* GitLab (or another network source) uses a certificate
   from an authority Adriano does not trust.

   *Check:* the authority's certificate is listed in
   :envvar:`ADRIANO_EXTRA_CA_CERTS`; ``adriano check-config`` prints
   the certificates that were added.
   On a non-production instance only, :envvar:`ADRIANO_TLS_VERIFY`
   turns the checks off.

A poll ends ``partial``
   *Cause:* some projects or files could not be listed or read.

   *Check:* the problem list of the poll; for GitLab, groups or
   projects that no longer exist or that the token cannot see.

Record pages say the content may be out of date
   *Cause:* the last poll failed or was partial, or the last success
   is older than :envvar:`ADRIANO_STALE_AFTER_MINUTES`.

   *Check:* that the namespace's runner is running and polls
   (``runners`` in ``/healthz``, the chip on the Sources page, the
   runner's log), and the Sources page.

A file is missing from the catalog
   *Cause:* the file is not indexed. Its name does not start with a
   date, or it is listed on the **Not indexed** page: it has no valid
   ``uuid``, its header is not valid YAML, another file already holds
   its UUID, or the source could not deliver it.

   *Check:* the **Not indexed** page, or the **Not indexed** count of
   the registration on the Sources page.
   The entry names the reason.
   Fix the file and poll again; the entry clears by itself.
   See :doc:`not-indexed`.

A file appears on the Not indexed page with ``duplicate_uuid``
   *Cause:* another file of the same namespace already holds the same
   UUID.
   The file that was indexed first keeps it.
   The same UUID in another namespace is no conflict.
   This usually comes from copying a file without changing its
   ``uuid``.

   *Check:* the entry links to the record that holds the UUID.
   Give the copy a new UUID.

A moved file did not move its record
   *Cause:* the old file is still in the source or its listing was
   incomplete, so it still holds the UUID; the new file is listed as a
   duplicate.

   *Check:* the poll result of the registration
   (``partial`` means a listing was incomplete) and the old location.
   Once a complete listing no longer has the old file, the next poll
   moves the record.

Approval
--------

Every record of a namespace says the approval policy is missing
   *Cause:* the namespace has no ``approval_policy``, or it names a
   policy that is not in ``approval_policies`` or is invalid;
   ``/healthz`` shows ``policies: problems``.

   *Check:* ``check-config`` names the namespace and the reason; fix
   the policy and restart the container.

``check-config`` reports that ``approval_policy`` or ``rbac`` was replaced
   *Cause:* the catalog file still has a top-level ``approval_policy``
   or ``rbac`` section.
   Adriano ignores both.

   *Check:* declare the policies under ``approval_policies`` and name
   one in each ``namespaces[].approval_policy``; move the grants to
   ``access`` and ``namespaces[].access``
   (:doc:`catalog-file`).

A registration is disabled with "its namespace changed"
   *Cause:* the catalog file gives a stored registration another
   namespace than the one it was stored with
   (``namespace_changed``).
   The registration keeps its stored namespace and its records.
   The log names both namespaces ("namespace changed from A to B").

   *Check:* put the registration back into its namespace, or give it a
   new ``id`` to register the project in the new namespace.

A reviewer cannot decide
   *Cause:* they are neither in ``reviewers.users`` nor hold a role in
   ``reviewers.roles``; or the record's file is not valid UTF-8; or they
   are the recorded author and self-approval is off.

   *Check:* their ``issuer|subject`` and roles against the policy of
   the record's namespace, and that they have ``read`` on that
   namespace: deciding needs it.

CI pushes
---------

Push answers 401 ``invalid_push_token``
   *Cause:* wrong or rotated token, unknown or disabled
   ``source_id``, or the token variable is not set in the container.

   *Check:* ``check-config`` warns about unset push token variables;
   compare the CI variable with the container's value.

Push answers 403 ``push_disabled`` or ``project_out_of_scope``
   *Cause:* the registration lacks ``push`` in ``intake``, or the
   project is not in its ``scope``.

   *Check:* the registration in the catalog file.

Push answers 409 ``duplicate_uuid``
   *Cause:* the ``adr_uuid`` is held by a published record, or by a
   candidate of the same ref, in another project or registration.

   *Check:* that the file has its own UUID and that ``project`` is the
   project the record lives in.
   The refused push is listed on the **Not indexed** page.

All other push errors are listed in
:ref:`operator/ci-push:What the answer means`.
