Upgrading
=========

An upgrade may change the database schema.
Adriano applies the change itself, once, before the new release
serves, and it cannot be undone by starting the old image again.
The only way back is restoring a backup.

Upgrade steps
-------------

#. Read what changed in the release you upgrade to.
#. **Back up the database** (:doc:`backup-restore`).
#. Pick the new full version tag (:doc:`deploy/index`).
#. Validate your catalog file against the new release:

   .. code-block:: sh

      docker compose run --rm --no-deps adriano adriano check-config

#. Scale the runners to 0, so no poll runs during the schema update
   (``docker compose stop runner-platform``, or
   ``kubectl scale deployment/adriano-runner-default --replicas=0``,
   for every runner).
#. Roll out the new version, as described for your platform
   (:doc:`deploy/docker-compose` or :doc:`deploy/kubernetes`).
   While the schema update runs, the old release may keep serving;
   plan a short maintenance window anyway, since the old release may
   not work against the new schema.
#. Verify as after a fresh deployment, then scale the runners back
   to 1 (``docker compose start``, or ``kubectl scale
   deployment/adriano-runner-default --replicas=1``).

Upgrading to the BFF session
----------------------------

The release that introduced server-side sessions (ADR 0022) changes
how people sign in.
It is a breaking change; do these steps before rolling it out:

#. Generate a session key and keep it secret:

   .. code-block:: sh

      python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

#. At your identity provider, switch the Adriano client to
   **confidential** (client authentication on) and note its secret.
   Make sure refresh tokens rotate and ``offline_access`` is allowed
   (:doc:`authentication`).
#. Set :envvar:`ADRIANO_SESSION_KEY` and
   :envvar:`ADRIANO_OIDC_CLIENT_SECRET`.
   Remove ``ADRIANO_OIDC_REDIRECT_URI`` and
   ``ADRIANO_OIDC_POST_LOGOUT_REDIRECT_URI``; the addresses derive from
   the request.
#. Check that your proxy passes ``Host`` unchanged and that
   :envvar:`ADRIANO_FORWARDED_ALLOW_IPS` trusts it.
#. Roll out as usual.
   The schema update adds the session tables.

Every user signs in once after the upgrade.
Scripts that called the user API with a bearer token stop working;
CI push tokens are unaffected.
The ``adriano mint-dev-token`` command and the ``/auth/dev/token``
endpoint no longer exist.

How the schema update runs
--------------------------

By default every container applies pending schema updates before it
starts serving, under a database lock.
Containers that start at the same time are safe: one applies the
update, the others wait for it and find nothing left to do.
When the schema is already current, the step does nothing.

You can take the step out of the serving containers by setting
:envvar:`ADRIANO_MIGRATE_ON_START` to ``false`` and running the
update yourself with the same image:

.. code-block:: sh

   adriano migrate

Do this on Kubernetes (as an init container, see
:doc:`deploy/kubernetes`) or when the update needs the database
owner's credentials while the application runs with a restricted user
(see :doc:`backup-restore`).
``adriano migrate`` exits with ``0`` on success and ``2`` when the
database is unreachable or an update fails.

If the update fails
-------------------

The new container exits (with migrate-on-start) or the migrate step
fails (init container or ``adriano migrate``), and the new release
does not serve.

#. Read the reason in the container log
   (``docker compose logs adriano``, or
   ``kubectl logs deployment/adriano -c migrate``).
#. Fix it (usually database connectivity, credentials or missing
   privileges of the owner) and start the new release again.
#. If the release itself cannot be applied, restore the backup and
   go back to the previous version.

Upgrading to public namespaces
------------------------------

The release that introduced public namespaces (ADR 0028) changes
nothing until you mark a namespace public:
without one, signed-out visitors still get the sign-in screen.
Two things change for everyone:

- Every response under ``/api/`` and ``/auth/`` now carries
  ``Cache-Control: no-store`` and ``Vary: Cookie``, so the API is no
  longer cacheable.
  Check that a caching proxy in front of Adriano does not override
  them (:doc:`authentication`).
- ``adriano check-config`` prints ``public=`` for each namespace and
  rejects ``public`` in the top-level ``access`` block.
  Run it before rolling out (:doc:`catalog-file`).

To open a namespace, set ``public: true`` in its own ``access`` block
and restart the container.

Upgrading to ingest runners
---------------------------

The release that introduced one ingest runner per namespace (ADR
0029) replaces cron and the Kubernetes ``CronJob``, and moves the
source access tokens out of the web.
It is a breaking change; do these steps before rolling it out:

#. Remove the poll schedule: the cron entries, systemd timers or the
   ``CronJob`` (``kubectl delete cronjob adriano-poll``).
#. Add one runner for every namespace that has a source with ``poll``
   in its ``intake``: a ``runner-<namespace>`` service in Compose, a
   Deployment and a Secret per namespace in Kubernetes
   (:doc:`polling`).
#. Move every source access token (``token_env`` of a ``gitlab``
   source) from the web's ``.env`` or Secret to the env file or
   Secret of the runner of the source's namespace.
   The web needs none.
   Give each runner its database address as well; a runner does not
   read the web's ``.env``.
#. Mount the folders of ``filesystem`` sources into the runner of
   their namespace instead of the web.
#. If the database goes through PgBouncer in transaction mode,
   connect the runners to PostgreSQL directly or in session mode.
#. Roll out as usual, and check that ``/healthz`` reports
   ``runners: ok``.

The routes ``POST /api/v1/sources/poll`` and
``POST /api/v1/sources/{id}/poll`` no longer exist; scripts use
``POST /api/v1/ns/<namespace>/sources/jobs`` instead
(:doc:`/developer/http-api`).
A missing access token no longer disables the source: it is a failed
poll, and the source stays enabled.
A namespace you remove from the catalog file keeps its rows, hidden.
A database created by a development build from before this release
has to be recreated, because the initial schema changed.
