Command-line reference
======================

The Adriano image contains the ``adriano`` command.
``adriano`` without a command prints the list of commands and exits
with code ``2``.
It uses the same environment as the running container.

.. code-block:: sh

   # Compose, in a new container
   docker compose run --rm --no-deps adriano adriano <command>
   # Kubernetes
   kubectl exec deployment/adriano -- adriano <command>

``adriano serve``
-----------------

.. program:: adriano serve

The container command: applies pending database migrations (unless
:envvar:`ADRIANO_MIGRATE_ON_START` is ``false``), then serves the web
UI and the API on port 8000 with :envvar:`ADRIANO_WORKERS` worker
processes, and starts the built-in runner (:doc:`sources`).
If a setting is missing or not usable (:doc:`configuration`) or the
migration fails, the command exits with code ``2`` and serves nothing.
On SIGTERM it finishes running requests and stops within about ten
seconds.

``adriano migrate``
-------------------

.. program:: adriano migrate

Applies pending database migrations under a database lock and exits.
Running it several times, or at the same time, is safe.
Use it as an init container or before a rollout when
:envvar:`ADRIANO_MIGRATE_ON_START` is ``false`` (:doc:`upgrades`).

Exit codes: ``0`` on success, ``2`` when the database is unreachable
or a migration fails.
