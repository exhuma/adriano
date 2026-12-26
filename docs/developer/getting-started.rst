Getting started
===============

This page sets up a development environment, starts the application
with sample data and lists every ``task`` command.

Prerequisites
-------------

- `uv <https://docs.astral.sh/uv/>`_, which also installs the required
  Python version (3.14 or newer).
- `Node.js <https://nodejs.org/>`_ 20 or newer for the frontend.
- `Docker <https://www.docker.com/>`_ for the ephemeral database and
  the demo stack.
- `go-task <https://taskfile.dev/>`_ version 3, which provides the
  ``task`` command.

Dev container
^^^^^^^^^^^^^

The repository ships a dev container in ``.devcontainer/``.
It is based on the Ubuntu dev container image with Python 3.14,
Node 24 and Docker-outside-of-Docker.
Its ``init.bash`` post-create script installs ``uv`` and ``task`` if
they are missing, checks out the git submodule, and runs ``uv sync``
in ``backend/`` and ``npm ci`` in ``frontend/``.
It forwards the ports 8100 (backend), 5173 (frontend dev server) and
55432 (database).
Inside the container only the environment file and the catalog below
still need to be created.

Set up the environment
----------------------

.. code-block:: sh

   # Dev-only settings; both secrets must stay unset in production.
   cp .env.example .env
   openssl rand -hex 32          # use the output as the dev secret

   # A configured catalog to poll: the bundled demo catalog.
   cp catalog.demo.yaml catalog.yaml

   # Backend dependencies.
   cd backend && uv sync && cd ..

Edit ``.env`` and set:

.. code-block:: sh

   ADRIANO_DEV_AUTH_ENABLED=true
   ADRIANO_DEV_SHARED_SECRET=<output of openssl rand -hex 32>
   ADRIANO_SESSION_KEY=<output of the command below>
   VITE_DEV_AUTH=true

Generate the session key with:

.. code-block:: sh

   cd backend && uv run python -c \
     "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

The first two switch on the backend's dev-only session path and
the ``/auth/dev`` routes; dev sessions are encrypted with the third.
``VITE_DEV_AUTH`` shows the "Dev sign-in" dialog in the Vite dev
server.
Production builds never contain that dialog, whatever the variable
says (see :doc:`frontend`).
``.env.example`` documents every ``ADRIANO_`` setting; the defaults
already point at the ephemeral database on port 55432.
``catalog.yaml`` is gitignored, as is ``.env``.

Run the application
-------------------

.. code-block:: sh

   task dev

starts the ephemeral Postgres container, applies the Alembic
migrations and runs the backend on port 8100 and the Vite dev server
on port 5173.
Ctrl-C stops both servers; the database keeps running until
``task db:down``.

To run the steps separately, use one terminal each:

.. code-block:: sh

   task db:up          # ephemeral database (no-op if running)
   task migrate        # apply migrations
   task dev:backend    # backend with reload, port 8100
   task dev:frontend   # frontend, port 5173

Index the sample ADRs from ``samples/adr-root`` in another terminal,
one namespace at a time:

.. code-block:: sh

   task poll -- --namespace platform
   task poll -- --namespace payments

"Poll now" in the dev UI queues a job that only a runner works off.
Start one per namespace, each in its own terminal:

.. code-block:: sh

   task runner -- --namespace platform
   task runner -- --namespace payments

``task poll`` is the one-shot way to index the samples; ``task dev``
starts no runner.

Open http://localhost:5173.
The backend answers on http://localhost:8100; with it running,
``curl -fsS localhost:8100/healthz`` reports the state of each
subsystem.

Sample data
^^^^^^^^^^^

``samples/adr-root`` is a ready-made source tree.
It contains one example for each kind of record and each validation
finding, which makes it the quickest way to see how the indexer
reacts.
Each entry below names a file under ``samples/adr-root`` unless
stated otherwise.
The demo catalog (``catalog.demo.yaml``) has two namespaces:
``platform`` holds the ``platform`` and ``central`` projects
(registration ``central``) and ``payments`` holds the ``payments``
project (registration ``payments``).
The role ``reader`` reads ``platform`` only, ``adr-reviewer`` reads
both and ``admin`` reads and operates both, so signing in as the
Reader shows placeholders for everything linked into ``payments``.
``platform`` is public and ``payments`` is private.
A signed-out visitor therefore sees the published ``platform`` ADRs
with their outcomes but no reviewer names, and a placeholder
("ADR in another namespace (no access)") for the ``payments`` ADR that
updates the PostgreSQL decision.
It sees no ``payments`` record, no candidate, and neither the Sources
nor the Not indexed page.

Legacy file
   ``platform/doc/decisions/2024-01-10-use-postgresql.md`` has only
   ``uuid``, ``decision-date`` and ``signed-off-by``.

Legacy ``deprecates``
   ``payments/doc/decisions/2024-02-02-retire-legacy-invoicing.md``
   uses the legacy alias of ``obsoletes``.

Obsolete ``kind`` line
   ``payments/doc/decisions/2024-09-09-adopt-event-sourcing.md`` is
   current-schema but keeps ``kind: decision`` on purpose, to show
   the ``obsolete_kind_field`` warning.
   It also carries the one link across namespaces,
   ``updates: [platform:113c10a5-...]``, to the PostgreSQL decision of
   ``platform``.

``obsoletes``
   ``platform/doc/decisions/2025-02-20-add-rest-gateway-for-grpc-services.md``
   points at the record it replaces.

``updates``
   ``central/doc/decisions/2025-08-01-add-trace-id-propagation.md``
   points at the earlier record it updates.

Draft
   ``platform/doc/decisions/2025-09-01-move-feature-flags-into-config.md``
   is a draft that ``obsoletes`` the feature-flag decision.
   Nobody can decide it, and the feature-flag decision stays active
   until the ``draft`` line is removed.

Errata
   ``platform/doc/decisions/errata/2025-05-01-grpc-adoption-erratum.md``
   is a technical erratum with original text, corrected text and
   notes.
   ``payments/doc/decisions/errata/2023-12-04-stripe-wording-fix.md``
   is an editorial one.

Broken link (``missing_target``)
   ``platform/doc/decisions/2025-04-10-broken-link-example.md``

Nested folders
   ``platform/doc/decisions/2024/2024-11-01-use-feature-flags.md``

Ignored file
   ``central/doc/decisions/README.md`` is not an ADR and discovery
   skips it.

Not indexed
   Three files demonstrate the "Not indexed" page,
   one reason each.
   They are not records, so they show up there and nowhere else:

   * ``platform/doc/decisions/2025-01-05-broken-yaml-frontmatter.md``
     has invalid YAML (``bad_yaml``).
   * ``platform/doc/decisions/2025-03-01-bad-uuid-example.md`` has an
     invalid UUID (``bad_uuid``).
   * ``platform/doc/decisions/2025-06-01-shared-event-bus.md`` carries
     the UUID of
     ``central/doc/decisions/2025-07-01-duplicate-uuid-central.md``
     (``duplicate_uuid``).
     Both projects are in the ``platform`` namespace.
     The central file is indexed first, because projects are applied
     in name order, so it holds the UUID.
     Give the platform file a new UUID and poll again to see its entry
     clear and the file appear in the catalog.

Candidate pushes
   ``samples/candidates/`` holds push bodies, including an erratum
   candidate for a published decision.
   ``samples/push-candidate.sh`` sends them, through the registration
   whose namespace holds the ADRs they link to: the erratum candidate
   goes through ``payments``, the others through ``central``; see
   :doc:`/operator/ci-push`.

Dev sign-in
^^^^^^^^^^^

The "Dev sign-in" chip offers preset identities: Reader, Reviewer and
Operator.
The presets are derived from the roles in the loaded
``catalog.yaml``, so a preset the catalog cannot satisfy is hidden.
Roles can always be typed by hand.
The dialog uses the backend's ``POST /auth/dev/login`` and
``GET /auth/dev/roles`` routes.
Login creates a server-side dev session and sets the session cookie,
so a reload keeps you signed in.

To call the API from the command line, sign in with a cookie jar
(the cookie is ``Secure``, which ``curl`` honours for
``localhost``):

.. code-block:: sh

   curl -c jar -H 'X-Adriano-CSRF: 1' -H 'Content-Type: application/json' \
     -d '{"sub": "alice", "roles": ["admin"]}' \
     localhost:8100/auth/dev/login
   curl -b jar localhost:8100/api/v1/me

The backend logs a warning at startup whenever the dev path is active.

Demo stack
----------

``task demo`` builds and starts the containerised stack (the database,
the ``adriano`` image with the production web UI and one ingest runner
per demo namespace), waits for it to become healthy and for the
runners to poll the sample ADRs, and prints how to sign in.
It generates a gitignored ``.env.demo`` with dev auth enabled and a
push token for each registration, and an empty env file for each
runner (``.env.runner-platform`` and ``.env.runner-payments``); never
reuse those values outside a throwaway local demo.

The stack publishes Adriano on http://localhost:8180.
Because that web UI is a production build, it has no dev sign-in.
Run ``task demo:ui`` in another terminal for a Vite dev server on
port 5180 with dev sign-in that proxies to the demo backend.
``task demo:poll`` smoke-tests poll jobs against the running stack
(it stops and restarts the payments runner) and ``task demo:down``
discards the stack and its volumes.
Set ``COMPOSE="podman compose"`` to use Podman.

For production deployments, see :doc:`/operator/index`.

Taskfile reference
------------------

``task --list`` prints the same list.
Pass extra arguments to the underlying command after ``--``.

``task frontend:install``
   Check out the shared components if they are missing, and install
   the frontend dependencies with ``npm ci``.
   Skipped while ``node_modules`` matches ``package-lock.json``;
   the other frontend tasks depend on it.

``task db:up``
   Start the ephemeral dev and test Postgres container
   ``adriano-db`` on host port 55432 and create the ``adriano_test``
   database.
   A no-op if it is already running.

``task db:down``
   Stop and discard the container, including its data.

``task db:reset``
   Discard and recreate the container.

``task migrate``
   Apply the Alembic migrations to the dev database.

``task dev``
   Start the database, migrate, then run backend and frontend dev
   servers in parallel.

``task dev:backend``
   Run the FastAPI dev server with reload on port 8100.
   A relative ``ADRIANO_CONFIG_FILE`` is resolved against the
   repository root.

``task dev:frontend``
   Run the Vite dev server on port 5173.

``task poll -- --namespace ID``
   Poll one namespace's source registrations into the dev database.
   ``task poll -- --namespace ID --source ID`` polls one registration.

``task check-config``
   Validate ``catalog.yaml`` and print the namespaces, approval
   policies, registrations and any problems.

``task bench:seed``
   Reset and migrate the dev database (never the test database) and
   seed the deterministic synthetic benchmark corpus, by default
   20,000 records in 100 projects.
   Override with ``-- --records N --projects M``.

``task bench``
   Seed the default corpus, start a four-worker backend with a
   throwaway dev secret and run the latency benchmark
   ``backend/bench/bench.py`` at concurrency 1 and 8.
   Writes ``bench-results.json``.

``task lint``
   Run ``ruff check`` and ``ruff format --check`` in ``backend/`` and
   ESLint plus the type check in ``frontend/``.

``task test``
   Run the backend pytest suite and the frontend Vitest suite.

``task build``
   Build the production frontend bundle and verify that it contains
   no dev-login code.

``task docs``
   Build this documentation into ``docs/_build/html``.
   Warnings are errors, as in CI.

``task docs:serve``
   Build the documentation, then serve it on http://localhost:8765.

``task demo``
   Build and start the demo stack described above.

``task demo:poll``
   Check poll jobs and runners on the demo stack
   (``scripts/smoke_poll_jobs.sh``).

``task demo:down``
   Stop and discard the demo stack.

``task demo:ui``
   Run the Vite dev server with dev sign-in against the demo backend.
