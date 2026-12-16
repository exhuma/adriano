Command-line reference
======================

The Adriano image contains the ``adriano`` command.
``adriano serve`` (the web UI and the API) and ``adriano runner`` (one
per namespace) run for as long as the deployment does; the other
commands are administrative tasks you run as one-off commands.
``adriano`` without a command prints the list of commands and exits
with code ``2``.

.. code-block:: sh

   # Compose, in the running container
   docker compose exec adriano adriano <command>
   # Compose, in a new container
   docker compose run --rm --no-deps adriano adriano <command>
   # Kubernetes
   kubectl exec deployment/adriano -- adriano <command>

It uses the same environment and catalog file as the running
container.
No command cleans up sign-in sessions: every sign-in deletes the
expired ones (:doc:`authentication`).

``adriano serve``
-----------------

.. program:: adriano serve

The container command: applies pending database migrations (unless
:envvar:`ADRIANO_MIGRATE_ON_START` is ``false``), then serves the web
UI and the API on port 8000 with :envvar:`ADRIANO_WORKERS` worker
processes.
If the migration fails, the command exits with code ``2`` and serves
nothing.
You rarely run it by hand.

``adriano migrate``
-------------------

.. program:: adriano migrate

Applies pending database migrations under a database lock and exits.
Running it several times, or at the same time, is safe.
Use it as an init container or before a rollout when
:envvar:`ADRIANO_MIGRATE_ON_START` is ``false`` (:doc:`upgrades`).

Exit codes: ``0`` on success, ``2`` when the database is unreachable
or a migration fails.

``adriano check-config``
------------------------

.. program:: adriano check-config

Validates the catalog file and the sign-in settings.
It prints the namespaces with their sources count, approval policy and
the roles granted each permission (top-level grants included), whether
each is public, the
roles granted on every namespace, the approval policies and the
registrations with their namespace.
Needs no database, so it works before the first start.

.. code-block:: text

   Configuration file: /app/catalog.yaml (ok)
   Namespaces (2):
     platform: Platform engineering (1 sources; policy: architecture-board v1)
       access: read: adr-admin, adr-reader; operate: adr-admin; public=true
     payments: Payments (1 sources; policy: architecture-board v1)
       access: read: adr-admin, adr-reader; operate: adr-admin; public=false
   Access on every namespace: read: adr-admin; operate: adr-admin
   Approval policies (1):
     architecture-board v1, required=true
   Registrations (2):
     gitlab-platform [gitlab] (namespace: platform) enabled (intake: poll, push; ref: @project-default)
     central [filesystem] (namespace: payments) DISABLED: root: Field required
   Problems (3):
     warning: sources[0] (gitlab-platform): push token env var ADRIANO_PUSH_TOKEN_PLATFORM is not set
     warning: sources[0] (gitlab-platform): push intake is enabled but no push token is set; every push is refused
     error: sources[1] (central): disabled: root: Field required
   Authentication: oidc

Each problem is an ``error`` (something is disabled or blocked) or a
``warning`` (works, but probably not as intended, such as an unset
push token).
Warnings also cover an approval policy that no namespace uses, a
namespace without sources, a namespace that no role can read,
``adriano:signed-in`` in an ``operate`` list, and a reviewer role that cannot read a namespace its policy covers.

Exit codes: ``0`` without errors (warnings allowed), ``1`` with at
least one error.
Run it after every change to the catalog file and before every
upgrade.

.. option:: --namespace <id>

   Check what a runner of this namespace needs.
   It prints the namespace's registrations and, for each, whether every
   environment variable its source reads is set (names only, never
   values).
   Push-token warnings and the problems of other namespaces are left
   out, because a runner holds no push tokens.

   .. code-block:: text

      Configuration file: /app/catalog.yaml (ok)
      Namespace: platform (Platform engineering)
      Registrations (2):
        central [filesystem] (namespace: platform) enabled (intake: poll, push; ref: local)
          secrets: none needed
        gitlab-platform [gitlab] (namespace: platform) enabled (intake: poll, push; ref: @project-default)
          secrets: ADRIANO_GITLAB_TOKEN_PLATFORM (NOT SET)
      Problems (0):

   Exit codes: ``1`` when the catalog file did not load, the namespace
   is not configured, a problem it prints has error severity, or an
   enabled registration that can be polled lacks a secret; ``0``
   otherwise.
   The first two print one of these lines (``adriano poll`` and
   ``adriano runner`` print the same):

   .. code-block:: text

      error: the catalog file did not load (missing): configuration file /app/catalog.yaml not found; copy catalog.example.yaml or set ADRIANO_CONFIG_FILE
      error: namespace 'nope' is not configured (configured: payments, platform)

``adriano runner``
------------------

.. program:: adriano runner

Runs the ingest runner of one namespace: a long-running process that
polls that namespace's registrations, and only those, so it needs only
that namespace's source secrets (``adriano check-config --namespace``
lists them).
Run one for every namespace with a registration that has ``poll`` in
its ``intake``.

.. code-block:: sh

   adriano runner --namespace platform

.. option:: --namespace <id>

   The namespace to run. Required.

On start, the runner waits until the database schema is up to date
(it never migrates; ``adriano serve`` or ``adriano migrate`` does),
stores the namespace's registrations from the catalog file, and polls
the whole namespace once.
After that it polls the whole namespace every
``ADRIANO_POLL_INTERVAL_MINUTES`` minutes (default ``15``), counted
from the end of the last poll of the whole namespace, and runs every
poll requested with **Poll now** on the Sources page or through the API
within a few seconds.
``ADRIANO_POLL_INTERVAL_MINUTES=0`` polls on request only, plus the
poll at start.
Finished polls are kept for 7 days.

A second runner of the same namespace waits as a standby, tries again
every 30 seconds and takes over when the first one stops.
Runners of different namespaces do not affect each other.
A namespace removed from the catalog file has no runner: its records
stay in the database, hidden.

The runner holds a lock in its database session for as long as it
runs.
Connect it to PostgreSQL directly or through a pooler in session mode;
a pooler in transaction mode (PgBouncer ``pool_mode = transaction``)
breaks the lock.

Liveness: the runner touches the file ``/tmp/adriano-runner-alive``
at least every 15 seconds while it works normally, also while it waits
for the database schema or, as a standby, for the lock.
The file goes stale when the runner is stuck, for example on a
database that does not answer, and when a single poll runs for more
than 30 minutes.
Once it has started, the runner then logs a critical message and exits
with code 1, so a restart policy that restarts exited processes brings
it back; the next runner marks that poll as failed (``runner_lost``).
While it still waits for the schema or the lock, only the file goes
stale: restart the runner when the file is older than 90 seconds.

SIGTERM or SIGINT (Ctrl+C) lets the current poll finish, records the
stop and exits.
Give the runner a stop timeout long enough for one poll of its
namespace.

Exit codes:

``0``
   Stopped by SIGTERM or SIGINT.
``1``
   The runner lost its database connection, and with it the lock,
   or the database failed. Restart it.
``2``
   ``--namespace`` is missing, the catalog file did not load or the
   namespace is not configured.

``adriano poll``
----------------

.. program:: adriano poll

Polls one namespace now, the same way its runner does: stores the
namespace's registrations from the catalog file, then polls every
enabled registration of that namespace that has ``poll`` in its
``intake``, one after another, in the order of the catalog file.
Other namespaces are left as they are; poll each namespace on its own.

.. code-block:: sh

   adriano poll --namespace platform

It needs the namespace's runner lock, so it runs only where no
``adriano runner`` runs for the namespace.
While one does, ``adriano poll`` exits with code ``2`` and polls
nothing; use **Poll now** on the Sources page or
``POST /api/v1/ns/<id>/sources/jobs`` to have the runner poll instead.

.. option:: --namespace <id>

   The namespace to poll. Required.

.. option:: --source <id>

   Poll only this registration of the namespace.
   If a poll of the whole namespace is already waiting for its runner,
   ``adriano poll`` runs that one instead and says so.

Output: one line per registration with its status and counts
(projects, documents, fetched, unchanged, created, updated, deleted,
moved, failed), followed by its problems:

.. code-block:: text

   gitlab-platform: ok (projects 12, documents 87, fetched 3, unchanged 84, created 1, updated 2, deleted 0, moved 0, failed 0)

Exit codes:

``0``
   Every polled registration is ``ok``, or there was nothing to poll.
``1``
   At least one is ``partial`` or ``failed``, the ``--source``
   registration cannot be polled (it is disabled or has no ``poll`` in
   its ``intake``), or the poll itself failed.
``2``
   ``--namespace`` is missing, the catalog file did not load, the
   namespace is not configured, ``--source`` is not a registration of
   the namespace, a runner of the namespace is running, or the
   database is unreachable.

See :doc:`polling` for what the statuses mean.

Development-only commands
-------------------------

These commands exist for development and benchmarking.
Do not use them on a production deployment.

``adriano seed-synthetic``
   Fills the database with generated test records for benchmarking.
   It refuses databases whose name does not look like a development
   or test database.
