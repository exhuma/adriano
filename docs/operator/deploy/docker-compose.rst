Docker Compose
==============

This page takes you from nothing to a running, healthy Adriano with
Docker Compose, against your own identity provider.
Read :doc:`index` first; it explains what you deploy and how to
register the identity provider client.
Read this page top to bottom; every step is required unless marked
optional.

Prerequisites
-------------

- Docker Engine with Docker Compose v2.24 or newer.
  Older Compose versions cannot read the optional environment file
  this stack uses.
- The things listed in :doc:`index`: an identity provider client, a
  record source and a TLS-terminating ingress or load balancer.

Obtaining the stack
-------------------

Download ``docker-compose.yml`` and ``deploy/compose.defaults.env``
from the source archive of the release you deploy, and keep the
relative paths: put ``compose.defaults.env`` in a ``deploy/`` folder
next to ``docker-compose.yml``.

The stack has these services:

``db``
   PostgreSQL 18 with a named volume (``adriano-db-data``).
   Remove it, and the ``depends_on`` entry of ``adriano``, if
   you use your own PostgreSQL (see `Using your own PostgreSQL`_).
``adriano``
   The Adriano image serving the web UI and the API.
   It is the only service published on the host (port 8180 by
   default), and it reads the sources (:doc:`../sources`).

Pin the image to one release in ``.env`` (next section) and pull it:

.. code-block:: sh

   docker compose pull

Configuration
-------------

You provide the settings in ``.env``, next to ``docker-compose.yml``.
Every setting is described in :doc:`../configuration`.
Keep this file out of version control; it holds secrets.

A minimal production ``.env``:

.. code-block:: sh

   # The release to run: a full version, never a channel
   ADRIANO_IMAGE_TAG=2026.10.1

   # Database (the bundled db service)
   ADRIANO_DB_PASSWORD=<long random password>
   ADRIANO_DATABASE_URL=postgresql://adriano:<same password>@db:5432/adriano

   # OIDC: Adriano is a confidential client of your provider
   ADRIANO_OIDC_ISSUER=https://idp.example.com/realms/adr
   ADRIANO_OIDC_CLIENT_ID=adriano
   ADRIANO_OIDC_CLIENT_SECRET=<client secret>
   # Encrypts the secrets in the database. Generate once with:
   # openssl rand -base64 32 | tr '+/' '-_'
   ADRIANO_ENCRYPTION_KEY=<encryption key>
   ADRIANO_OIDC_AUDIENCE=adr_viewer
   ADRIANO_OIDC_ROLES_CLAIM=realm_access.roles
   # Roles whose holders run the instance
   ADRIANO_OIDC_ADMIN_ROLES=adr-admin

The bundled database address uses the default credentials.
When you change :envvar:`ADRIANO_DB_PASSWORD`, change the password in
:envvar:`ADRIANO_DATABASE_URL` as well.
Choose the password before the first start: PostgreSQL takes it only
when it creates the database.

Folders and access tokens
~~~~~~~~~~~~~~~~~~~~~~~~~

Skip this if your sources are repositories that need no access token,
or if the managers enter the tokens in Adriano.

Write a configuration file for the built-in runner
(:doc:`../sources`), for example ``runner.toml``, and mount it with the
folders it names in a ``docker-compose.override.yml`` next to
``docker-compose.yml``:

.. code-block:: yaml

   services:
     adriano:
       volumes:
         - ./runner.toml:/etc/adriano/runner.toml:ro
         - /srv/adr:/srv/adr:ro

Name the file in ``.env``, and add the tokens it refers to:

.. code-block:: sh

   ADRIANO_RUNNER_CONFIG=/etc/adriano/runner.toml
   ADRIANO_GITLAB_TOKEN=<GitLab access token>

Bring-up
--------

#. Start the stack:

   .. code-block:: sh

      docker compose up -d

   Compose starts ``db``, waits until it is healthy, then starts
   ``adriano``.
   Adriano applies pending database migrations before it serves
   (set :envvar:`ADRIANO_MIGRATE_ON_START` to ``false`` to turn this
   off and run ``adriano migrate`` yourself).
#. Point your ingress or load balancer at the published port, with
   TLS.
   Pass the ``Host`` header through unchanged and forward the
   ``X-Forwarded-For`` and ``X-Forwarded-Proto`` headers.
   Sign-in builds its redirect address, and the CSRF check its
   expected origin, from the scheme and ``Host`` the browser used.
   Adriano trusts them only from the addresses in
   :envvar:`ADRIANO_FORWARDED_ALLOW_IPS`: set it to your proxy's
   address, or to ``*`` if only the proxy can reach the published
   port.
#. Sign in and create the first space (:doc:`/user/spaces`) with its
   sources (:doc:`/user/space-sources`).
#. If CI should push candidates, create the push tokens
   (:doc:`../ci-push`).

Verification
------------

#. The service is healthy:

   .. code-block:: sh

      docker compose ps -a

   ``adriano`` and ``db`` show ``healthy``.
#. The health endpoint answers:

   .. code-block:: sh

      curl -fsS http://localhost:8180/healthz

   A healthy production deployment answers:

   .. code-block:: json

      {"status": "ok", "database": "ok", "runners": "ok",
       "version": "2026.10.1"}

   ``version`` is the release you pinned.
   Every field is explained in :doc:`../health-and-logging`.
#. Open the web UI through your ingress and sign in.
#. Open the Sources page as a manager of a space.
   A few minutes after you added a source, it shows the status OK.

Trusting an internal certificate authority
------------------------------------------

If your identity provider or a source uses a certificate from an
internal certificate authority, give Adriano the authority's
certificate.
Adriano then trusts it in addition to the public authorities.
Put the PEM file (for example ``internal-ca.pem``) in a folder on the
Docker host, and mount that folder read-only in a
``docker-compose.override.yml`` next to ``docker-compose.yml``:

.. code-block:: yaml

   services:
     adriano:
       volumes:
         - ./ca:/etc/adriano-ca:ro

Then point :envvar:`ADRIANO_EXTRA_CA_CERTS` at the mounted folder in
``.env``:

.. code-block:: sh

   ADRIANO_EXTRA_CA_CERTS=/etc/adriano-ca

Adriano reads the ``*.pem`` and ``*.crt`` files of the folder.
A wrong path or a file without a certificate stops Adriano at start,
and the message names the file.

Upgrade and rollback
--------------------

An upgrade may change the database schema, and a schema change cannot
be undone by going back to the old image.
Back up the database first (:doc:`../backup-restore`).
Then:

#. Set ``ADRIANO_IMAGE_TAG`` in ``.env`` to the new version.
#. Pull and recreate:

   .. code-block:: sh

      docker compose pull
      docker compose up -d

   The container applies the migrations before it serves.
   Plan a short maintenance window: the old release may not work
   against the new schema.
#. Verify as above.

To roll back, set the previous version and run ``docker compose up
-d``.
That works only while the release you left did not change the
schema.
If it did, restore the backup taken before the upgrade
(:doc:`../backup-restore`) and then start the previous version.
:doc:`../upgrades` has the details.

Using your own PostgreSQL
-------------------------

To use a managed PostgreSQL (version 18 is what Adriano is tested
with):

#. Set :envvar:`ADRIANO_DATABASE_URL` in ``.env`` to its address.
   Your value wins over the bundled default.
#. Remove the ``db`` service and the ``depends_on`` entry of
   ``adriano`` from ``docker-compose.yml``.

For production, create the two database users described in
:ref:`operator/backup-restore:Database roles and tamper resistance`.
Run the migrations with the owner and the application with the
application user: start once with
:envvar:`ADRIANO_DATABASE_URL` set to the owner's address, then switch
it to the application user's address, or set
:envvar:`ADRIANO_MIGRATE_ON_START` to ``false`` and run the
migrations with the owner before each upgrade:

.. code-block:: sh

   docker compose run --rm --no-deps \
     -e ADRIANO_DATABASE_URL=<owner address> adriano adriano migrate
