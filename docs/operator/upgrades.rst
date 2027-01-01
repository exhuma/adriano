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

Upgrading from 2026.12.28
-------------------------

The database is upgraded as usual.
Do this before you start the new release:

#. List every server that your sources use under ``[hosts]`` in the
   configuration file of each runner (:doc:`sources`), also for the
   built-in runner (:envvar:`ADRIANO_RUNNER_CONFIG`).
   A runner no longer reads from a server that is not listed.
#. Set :envvar:`ADRIANO_OIDC_ADMIN_ROLES` if you have not.
   Without it, nobody can link a role to a space or open a space to
   people outside it.
   Linked roles and open spaces stay as they are.
#. Decide who may sign in (:ref:`who-may-sign-in`).

Two things look different afterwards:

- A decision that only a decision in another space updates or obsoletes
  is active again.
  If it should not be, its team records that
  (:ref:`other-team-replaces-ours`).
- A decision whose frontmatter uses YAML aliases is reported as a
  problem (``bad_yaml``).
  Write the values out.

Upgrading from a release with a catalog file
--------------------------------------------

Releases up to ``2026.12.26-alpha.1`` read their namespaces and sources
from a file, ``catalog.yaml``.
Adriano now keeps them in the database, as *spaces* and *sources* that
people manage in the web UI, and a built-in runner reads the sources
(ADR 0030, ADR 0031).

.. warning::

   A database of an earlier release can't be upgraded, and Adriano
   refuses to start on it.
   The approval history and the candidates in it are not carried over.

Move to a new database
~~~~~~~~~~~~~~~~~~~~~~

#. Stop Adriano and all runners, and keep a backup of the old
   database (:doc:`backup-restore`).
   Keep ``catalog.yaml`` too: you need its values below.
#. Create an empty database and point :envvar:`ADRIANO_DATABASE_URL`
   at it.
   With the bundled ``db`` service, ``docker compose down -v`` deletes
   the old one.
#. Take ``docker-compose.yml`` or the manifests from the new release.
   Remove the runner services, or the Deployments and Secrets of the
   runners, and the mount of ``catalog.yaml``.
#. Change the settings:

   .. list-table::
      :header-rows: 1

      * - Old
        - New
      * - ``ADRIANO_OIDC_AUTHORITY``
        - :envvar:`ADRIANO_OIDC_ISSUER`, exactly as the provider names
          itself
      * - ``ADRIANO_OIDC_AUDIENCE`` (optional)
        - :envvar:`ADRIANO_OIDC_AUDIENCE` is required; the old default
          was ``adr_viewer``
      * - ``ADRIANO_SESSION_KEY``
        - :envvar:`ADRIANO_ENCRYPTION_KEY`; the old key is fine
      * - ``ADRIANO_TLS_VERIFY``
        - remove; an internal certificate authority needs
          :envvar:`ADRIANO_EXTRA_CA_CERTS`
      * - ``ADRIANO_CONFIG_FILE``, ``ADRIANO_CATALOG_FILE_HOST``,
          ``ADRIANO_POLL_INTERVAL_MINUTES``,
          ``ADRIANO_STALE_AFTER_MINUTES``,
          ``ADRIANO_DEV_AUTH_ENABLED``, ``ADRIANO_DEV_SHARED_SECRET``
        - remove
      * - the variables with push tokens
        - remove
      * - the variables with access tokens of sources
        - keep them for the configuration file of the runner, or enter
          the tokens in the web UI

   :envvar:`ADRIANO_OIDC_ADMIN_ROLES` and
   :envvar:`ADRIANO_SPACE_CREATOR_ROLES` are new and optional.
   The client at the identity provider stays as it is.
   So is :envvar:`ADRIANO_OIDC_SIGN_IN_ROLES`: without it, everybody
   with an account at the provider may sign in and create spaces
   (:ref:`who-may-sign-in`).
#. Write the configuration file of the built-in runner with the servers,
   folders and access tokens of your sources (:doc:`sources`), and name
   it in :envvar:`ADRIANO_RUNNER_CONFIG`.
   The runner reads from nothing else.
   The folder of a source is the project itself, not the folder that
   contains the projects: name one for each project.
#. Start the new release.

Recreate the spaces and sources
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Do this as an administrator: only they may link roles, and create the
spaces that the configuration of the runner names.

#. For every namespace in ``catalog.yaml``, create a space with the id
   of the namespace as its short name, so that links between decisions
   stay valid (:doc:`/user/spaces`).
#. Choose who sees the space, and link the roles from ``access`` and
   from the approval policy to permissions (:doc:`/user/people`).
#. Add the sources (:doc:`/user/space-sources`).
   GitLab tokens need the scope ``read_repository`` in addition to
   ``read_api``.
#. Reviewers accept the published decisions again.

Change the CI jobs
~~~~~~~~~~~~~~~~~~

#. Create a push token for every source that CI pushes to, and replace
   the token in CI (:doc:`/user/push-tokens`).
#. Remove ``source_id`` from the body of the push: the token names the
   source (:doc:`ci-push`).
#. Push the open candidates again.

Change the clients of the API
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- Addresses changed from ``/ns/<id>/...`` to ``/spaces/<id>/...`` in
  the web UI, and from ``/api/v1/ns/<id>/...`` to
  ``/api/v1/spaces/<id>/...`` in the API (:doc:`/developer/http-api`).
- The header of state-changing requests is ``X-CSRF-Protection: 1``
  instead of ``X-Adriano-CSRF: 1``.
- The error codes ``not_authenticated`` (except for pushes),
  ``session_expired`` and ``invalid_token`` are now ``unauthorized``,
  ``csrf_failed`` is ``cross_site`` and ``auth_unavailable`` is
  ``unavailable``.
- ``GET /api/v1/me`` and recorded decisions identify a user by one
  ``id`` or ``actor_id`` instead of ``issuer`` and ``subject``.
- ``/healthz`` has no ``auth`` field.
- Scripts can read with an agent token, or an access token of the
  identity provider (:ref:`agents`).
