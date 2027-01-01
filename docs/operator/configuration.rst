Configuration reference
=======================

Adriano is configured with the environment settings on this page.
The built-in runner takes an optional file for folders, servers and
access tokens (:envvar:`ADRIANO_RUNNER_CONFIG`).
Spaces, their members and their sources are not configuration: people
manage them in Adriano (:doc:`authentication`, :doc:`sources`).

Settings take effect when the container starts.
Change a value, then recreate the container
(``docker compose up -d``, or ``kubectl rollout restart``).

Where to put settings
---------------------

Docker Compose
   Put every setting in the ``.env`` file next to
   ``docker-compose.yml``.
   It overrides the defaults shipped in
   ``deploy/compose.defaults.env`` (the address of the bundled
   database).
Kubernetes
   Put non-secret settings in a ConfigMap and secrets in a Secret,
   both passed to the container as environment variables
   (:doc:`deploy/kubernetes`).
``docker run``
   Pass each setting with ``-e``.

Values shown as ``<...>`` in the examples are placeholders.
Never copy them literally, and never commit real secrets.

Application settings
--------------------

.. envvar:: ADRIANO_DATABASE_URL

   :Required: yes; Adriano refuses to start without it
   :Default: none
   :Example: ``postgresql://adriano_app:<password>@pg.example.com:5432/adriano``

   Address of the PostgreSQL database, as a plain ``postgresql://``
   URL.
   Add ``?sslmode=require`` (or stricter) for a database outside your
   own network.
   A missing or malformed value stops the container at start.
   If the database is merely unreachable, Adriano still starts,
   but ``/healthz`` answers HTTP 503 and every page fails to load.
   With the bundled Compose stack the default points at the ``db``
   service; set this variable in ``.env`` to use another database.

.. envvar:: ADRIANO_MIGRATE_ON_START

   :Required: no
   :Default: ``true``
   :Example: ``false`` (Kubernetes, where an init container migrates)

   Whether the container applies pending database migrations before
   it starts serving.
   Containers starting at the same time are safe: one applies the
   migrations while the others wait.
   A migration can change the database in a way that cannot be undone
   (:doc:`upgrades`).
   Set it to ``false`` when you run ``adriano migrate`` yourself, for
   example as a Kubernetes init container or with a different
   database user; then a container never changes the schema on its
   own.
   If a migration fails, the container exits with code 2.

.. envvar:: ADRIANO_WORKERS

   :Required: no
   :Default: ``4``
   :Example: ``2``

   Number of worker processes in each container; at least ``1``.
   Raise it for more concurrent users.
   Each worker holds its own database connections and, with the
   built-in runner it starts, roughly 200 MiB of memory.
   Check the connection limit of your database and the memory limit of
   the container.

.. envvar:: ADRIANO_SERVE_PORT

   :Required: no
   :Default: ``8000``

   Port on which Adriano listens inside the container.
   The health check of the image and the examples expect ``8000``.

.. envvar:: ADRIANO_FORWARDED_ALLOW_IPS

   :Required: no
   :Default: ``127.0.0.1``
   :Example: ``10.0.0.5,10.0.0.6``, or ``*`` behind a Kubernetes
      ingress

   Comma-separated addresses of the proxies whose ``X-Forwarded-For``
   and ``X-Forwarded-Proto`` headers Adriano trusts.
   Behind an ingress or load balancer, set it to the proxy's address;
   otherwise Adriano sees every request as coming from the proxy and
   may build ``http://`` links.
   Sign-in needs this: the OIDC redirect address and the CSRF origin
   check use the request's scheme (from ``X-Forwarded-Proto``) and its
   ``Host`` header.
   The proxy must pass ``Host`` through unchanged;
   ``X-Forwarded-Host`` is ignored.
   ``*`` trusts every peer: use it only when nothing but the proxy
   can reach the container.

.. envvar:: ADRIANO_STATIC_DIR

   :Required: no; do not change
   :Default: ``/app/static`` in the image

   Folder with the web UI.
   The image sets it.
   If you unset it, the container serves the API only, without the
   web UI.
   A folder without an ``index.html`` stops the container at start.

.. envvar:: ADRIANO_VERSION

   :Required: no; do not set
   :Default: the release version of the image (``dev`` outside a
      release)

   The version that ``/healthz`` reports.
   The image sets it; it only helps you confirm which release runs.

.. envvar:: ADRIANO_SPACE_CREATOR_ROLES

   :Required: no
   :Default: none (everybody who is signed in)
   :Example: ``architect,team-lead``

   Roles whose holders may create spaces, separated by commas.

.. envvar:: ADRIANO_SPACES_PER_PERSON

   :Required: no
   :Default: ``10``

   How many spaces one person may create, at least ``1``.
   A deleted space counts for 30 more days.
   There is no limit for administrators.

.. envvar:: ADRIANO_BUILT_IN_RUNNER

   :Required: no
   :Default: ``true``

   Whether Adriano starts a runner of its own that reads the sources.
   With ``false``, sources are only read by runners you run yourself
   (:doc:`sources`).

.. envvar:: ADRIANO_RUNNER_CONFIG

   :Required: no
   :Default: none
   :Example: ``/etc/adriano/runner.toml``

   Path inside the container of the configuration file of the built-in
   runner: the servers, folders and access tokens it may use, and for
   which spaces (:doc:`sources`).
   Without it, the runner reads nothing.
   A missing or wrong file stops the container at start, with a
   message that names the mistake.

.. envvar:: SSL_CERT_FILE

   :Required: no; only for an internal certificate authority
   :Default: none (a standard set of public authorities is trusted)
   :Example: ``/etc/adriano/ca-bundle.pem``

   Path inside the container of a PEM file with the certificate
   authorities to trust for the identity provider.
   It *replaces* the standard set, so include the public authorities
   too if you still need them.
   Mount the file read-only.
   To trust an internal certificate authority, prefer
   :envvar:`ADRIANO_EXTRA_CA_CERTS`: it adds to the standard set
   instead of replacing it.

.. envvar:: ADRIANO_EXTRA_CA_CERTS

   :Required: no; only for an internal certificate authority
   :Default: none (only the standard set of public authorities is
      trusted)
   :Example: ``/etc/adriano-ca/internal-ca.pem``

   One or more paths inside the container, separated by commas.
   Each path is a PEM file (a bundle with several certificates is
   fine) or a folder; from a folder, Adriano reads the ``*.pem`` and
   ``*.crt`` files.
   Adriano trusts these certificates **in addition to** the standard
   set, so public endpoints keep working.
   They apply to the identity provider and to the sources that the
   built-in runner reads, unless its configuration has a ``ca_file``.
   Adriano always verifies certificates.
   If :envvar:`SSL_CERT_FILE` (or ``SSL_CERT_DIR``) is set, it
   replaces the standard set and these certificates are added to it.

   Every path must exist in every container that runs Adriano,
   including the ``adriano migrate`` init container.
   A path that is not mounted there stops the container at start.
   A file that cannot be read, holds no PEM certificate, or a folder
   without ``*.pem`` or ``*.crt`` files stops the container too, with
   exit code 2 and a message that names the file.
   The certificates are public, so a ConfigMap is fine; mount them
   read-only.
   See :doc:`deploy/docker-compose` and :doc:`deploy/kubernetes`.

Sign-in settings
----------------

Adriano signs users in as a confidential OIDC client.
:envvar:`ADRIANO_OIDC_ISSUER`, :envvar:`ADRIANO_OIDC_AUDIENCE`,
:envvar:`ADRIANO_OIDC_CLIENT_ID`, :envvar:`ADRIANO_OIDC_CLIENT_SECRET`
and :envvar:`ADRIANO_ENCRYPTION_KEY` are required: the web refuses to
start without them, and names the missing ones.
``adriano migrate`` needs none of the settings in this section.

.. envvar:: ADRIANO_OIDC_ISSUER

   :Required: yes
   :Default: none
   :Example: ``https://idp.example.com/realms/adr``

   Address of your OIDC identity provider, exactly as it names itself
   in its tokens (the ``iss`` claim), including a trailing slash if it
   has one.
   Adriano appends ``/.well-known/openid-configuration`` to find the
   provider's description, and refuses tokens of another issuer.
   Use an ``https://`` address in production.
   If the provider is unreachable, Adriano still starts and keeps
   serving (:doc:`authentication`).

.. envvar:: ADRIANO_OIDC_AUDIENCE

   :Required: yes
   :Default: none
   :Example: ``adr_viewer``

   Audience that access tokens must carry.
   Configure your identity provider to put this value into the
   audience of the access tokens it issues to the client of Adriano;
   tokens without it are refused.

.. envvar:: ADRIANO_OIDC_CLIENT_ID

   :Required: yes
   :Default: none
   :Example: ``adriano``

   Client ID of Adriano at your identity provider.
   Register it as a confidential client using the authorization code
   flow with PKCE (:doc:`deploy/index`).

.. envvar:: ADRIANO_OIDC_CLIENT_SECRET

   :Required: yes
   :Default: none
   :Example: ``<secret from the provider>``

   Secret of the confidential client.
   Adriano presents it when it exchanges the sign-in code and renews
   tokens.
   It is a secret: keep it out of version control and out of logs.

.. envvar:: ADRIANO_ENCRYPTION_KEY

   :Required: yes
   :Default: none
   :Example: output of ``openssl rand -base64 32 | tr '+/' '-_'``

   Encrypts the secrets in the database: the provider tokens of the
   sessions and the access tokens of sources.
   It is 32 random bytes in URL-safe Base64 (a Fernet key).
   It is a secret; keep a copy of it apart from the database
   (:ref:`operator/backup-restore:The encryption key`).
   Every replica must use the same key.
   Changing it signs every user out, and managers have to enter the
   access tokens of their sources again.
   A value that is not a valid key stops the container at start-up.

.. envvar:: ADRIANO_SESSION_IDLE_MINUTES

   :Required: no
   :Default: ``480``
   :Example: ``60``

   A session ends after this many minutes without a request.
   Activity extends it, but never beyond
   :envvar:`ADRIANO_SESSION_MAX_HOURS`.

.. envvar:: ADRIANO_SESSION_MAX_HOURS

   :Required: no
   :Default: ``24``
   :Example: ``12``

   A session ends this many hours after sign-in, however active the
   user is.
   The user then signs in again, usually without a password prompt
   while the provider session lasts.

.. envvar:: ADRIANO_OIDC_SCOPE

   :Required: no
   :Default: ``openid profile email offline_access``
   :Example: ``openid profile email offline_access``

   Scopes requested at sign-in.
   Keep ``offline_access``: without it the provider issues no refresh
   token, and sessions end when the first access token expires.

.. envvar:: ADRIANO_OIDC_ROLES_CLAIM

   :Required: no
   :Default: ``roles``
   :Example: ``realm_access.roles`` (Keycloak)

   Where in the access token the user's role names are, as a dotted
   path to a list of strings.
   Spaces can link these role names to permissions
   (:ref:`space-permissions`).
   If the path is missing from a token, that user has no roles; the
   permissions they hold as a member are not affected.

.. envvar:: ADRIANO_OIDC_ADMIN_ROLES

   :Required: no
   :Default: none
   :Example: ``adr-admin``

   Roles whose holders are administrators of the instance, separated
   by commas.
   Without one, nobody can link roles to a space, or open one to more
   than its members.
   An administrator manages the shared runners, links roles to the
   spaces that they manage, can appoint a manager
   for a space that has none left, and can list and delete the agent
   tokens of every user (:ref:`agents`).
   It gives no access to the content of a space.

.. envvar:: ADRIANO_OIDC_SIGN_IN_ROLES

   :Required: no
   :Default: none (everybody with an account at the provider)
   :Example: ``adr-user``

   Roles whose holders may sign in, separated by commas.
   Administrators always may.
   See :ref:`who-may-sign-in` before you leave it empty.

Docker Compose settings
-----------------------

These settings belong to the bundled ``docker-compose.yml``
(:doc:`deploy/docker-compose`).
They have no meaning on other platforms.

.. envvar:: ADRIANO_IMAGE_TAG

   :Required: yes, for any real deployment
   :Default: ``edge`` (the latest build of the main branch)
   :Example: ``2026.10.1``

   Tag of ``ghcr.io/exhuma/adriano`` to run.
   Use a full release version in production; a channel tag
   (``stable``, ``beta``, ``alpha``, ``rc``) or ``edge`` moves under
   you (:doc:`deploy/index`).

.. envvar:: ADRIANO_PORT

   :Required: no
   :Default: ``8180``
   :Example: ``8443``

   Host port on which Adriano is published (the container always
   listens on 8000).
   Point your ingress or load balancer at it.

.. envvar:: ADRIANO_BACKEND_ENV_FILE

   :Required: no
   :Default: ``.env``
   :Example: ``secrets.env``

   File on the Docker host whose variables are passed into the
   container, on top of the shipped defaults.
   Because the stack passes no other settings, this file is the single
   source of all of them, secrets included.
   A missing file is not an error; the settings are then simply unset.

.. envvar:: ADRIANO_DB_USER

   :Required: no
   :Default: ``adriano``

   User name of the bundled ``db`` service.
   Set it before the first start: the database is created with it,
   and changing it later does not rename the existing user.
   Update :envvar:`ADRIANO_DATABASE_URL` to match.

.. envvar:: ADRIANO_DB_PASSWORD

   :Required: yes, for any real deployment
   :Default: ``adriano``
   :Example: ``<long random password>``

   Password of the bundled ``db`` service.
   The default is only acceptable for a local demo.
   Set it before the first start: changing it later does not change
   the password stored in the existing database volume.
   Update :envvar:`ADRIANO_DATABASE_URL` to match.

.. envvar:: ADRIANO_DB_NAME

   :Required: no
   :Default: ``adriano``

   Database name of the bundled ``db`` service.
   Set it before the first start.
   Update :envvar:`ADRIANO_DATABASE_URL` to match.
