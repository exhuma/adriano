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
#. Roll out the new version, as described for your platform
   (:doc:`deploy/docker-compose` or :doc:`deploy/kubernetes`).
   While the schema update runs, the old release may keep serving;
   plan a short maintenance window anyway, since the old release may
   not work against the new schema.
#. Verify as after a fresh deployment.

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

Upgrading to spaces in the database
-----------------------------------

The release that moved the catalog file into the database (ADR 0031)
needs a **new, empty database** and fewer settings.
It refuses to start on a database of an earlier release.
Decisions recorded in the old database are not carried over.
A *namespace* is now a *space*, a *registration* a *source*, and a
*poll* a *sync*.

#. Stop Adriano and all runners, and keep a backup of the old
   database (:doc:`backup-restore`).
   Keep the catalog file: you need its values below.
#. Create an empty database and point :envvar:`ADRIANO_DATABASE_URL`
   at it.
   With the bundled ``db`` service, ``docker compose down -v`` deletes
   the old one.
#. Remove the runner services, Deployments and Secrets.
   The container reads the sources itself (:doc:`sources`).
#. Remove the catalog file, its mount, and these settings:
   ``ADRIANO_CONFIG_FILE``, ``ADRIANO_CATALOG_FILE_HOST``,
   ``ADRIANO_POLL_INTERVAL_MINUTES``, ``ADRIANO_STALE_AFTER_MINUTES``,
   ``ADRIANO_TLS_VERIFY`` and the push tokens.
   Sources behind an internal certificate authority need
   :envvar:`ADRIANO_EXTRA_CA_CERTS`.
#. If sources need access tokens or are folders, write the
   configuration file of the built-in runner and name it in
   :envvar:`ADRIANO_RUNNER_CONFIG`.
   The folder of a source is now the project itself, not the folder
   that contains the projects: name one for each project.
   GitLab tokens need the scope ``read_repository`` in addition to
   ``read_api``.
#. Start the new release.
   For every namespace of the catalog file, somebody creates a space
   with the namespace's id as its short name, so links between ADRs
   stay valid.
   They link the roles of ``access`` and of the approval policy to the
   permissions (:ref:`space-permissions`), choose the visibility, and
   add the sources.
#. Create a push token for every source that CI pushes to, and replace
   the token in CI.
   Remove ``source_id`` from the body of the push (:doc:`ci-push`).
   CI jobs have to push their candidates again.

Addresses in the web UI change from ``/ns/<id>/...`` to
``/spaces/<id>/...``, and in the API from ``/api/v1/ns/<id>/...`` to
``/api/v1/spaces/<id>/...`` (:doc:`/developer/http-api`).

Upgrading to the shared sign-in
-------------------------------

The release that moved sign-in to a shared library (ADR 0030) needs a
**new, empty database** and renamed settings.
It refuses to start on a database of an earlier release.
Decisions recorded in the old database are not carried over.

#. Stop Adriano and all runners, and keep a backup of the old
   database (:doc:`backup-restore`).
#. Create an empty database and point :envvar:`ADRIANO_DATABASE_URL`
   at it.
   With the bundled ``db`` service, ``docker compose down -v`` deletes
   the old one.
#. Change the settings:

   .. list-table::
      :header-rows: 1

      * - Old
        - New
      * - ``ADRIANO_OIDC_AUTHORITY``
        - :envvar:`ADRIANO_OIDC_ISSUER`, exactly as the provider names
          itself
      * - ``ADRIANO_SESSION_KEY``
        - :envvar:`ADRIANO_ENCRYPTION_KEY`; the old key is fine
      * - ``ADRIANO_OIDC_AUDIENCE`` (optional)
        - :envvar:`ADRIANO_OIDC_AUDIENCE` is required; the old default
          was ``adr_viewer``
      * - ``ADRIANO_DEV_AUTH_ENABLED``, ``ADRIANO_DEV_SHARED_SECRET``
        - remove

   :envvar:`ADRIANO_OIDC_ADMIN_ROLES` is new and optional.
#. If you had turned off certificate checks because of your identity
   provider, set :envvar:`ADRIANO_EXTRA_CA_CERTS` instead: sign-in
   always verifies certificates.
#. Roll out as usual.

The client at the identity provider stays as it is, with the same
redirect URI.

Clients of the API have to follow these changes:

- The header of state-changing requests is ``X-CSRF-Protection: 1``
  instead of ``X-Adriano-CSRF: 1``.
- The error codes ``not_authenticated`` (except for pushes),
  ``session_expired`` and ``invalid_token`` are now ``unauthorized``,
  ``csrf_failed`` is ``cross_site`` and ``auth_unavailable`` is
  ``unavailable``.
- ``GET /api/v1/me`` and recorded decisions identify a user by one
  ``id`` or ``actor_id`` instead of ``issuer`` and ``subject``.
- ``/healthz`` has no ``auth`` field.
- User routes no longer ignore the ``Authorization`` header: they
  accept the tokens of agents and answer 401 to anything else.
