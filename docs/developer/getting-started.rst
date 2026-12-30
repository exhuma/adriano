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
Inside the container only the environment file below still needs to be
created.

Set up the environment
----------------------

.. code-block:: sh

   cp .env.example .env

   # Backend dependencies.
   cd backend && uv sync && cd ..

``.env.example`` documents every ``ADRIANO_`` setting; the defaults
already point at the ephemeral database on port 55432.
``.env`` is gitignored.

Run the application
-------------------

.. code-block:: sh

   task dev

starts the ephemeral Postgres container and an identity provider with
test users, applies the database migrations and runs the
backend on port 8100 and the Vite dev server on port 5173.
It also creates the demo spaces with the samples, unless they exist.
Ctrl-C stops both servers; the containers keep running until
``task db:down`` and ``task dev:idp:down``.
Open http://localhost:5173 and sign in as one of the
:ref:`test users <test-users>`.

To run the steps separately, use one terminal each:

.. code-block:: sh

   task db:up          # ephemeral database (no-op if running)
   task dev:idp        # identity provider (no-op if running)
   task migrate        # apply migrations
   task dev:backend    # backend with reload, port 8100
   task dev:frontend   # frontend, port 5173
   # the demo spaces; push tokens go to .demo-tokens.env
   scripts/demo_setup.py http://localhost:8100 .demo-tokens.env

The backend starts the built-in runner, which reads the samples of this
folder (``deploy/demo/runner.toml``).

The backend answers on http://localhost:8100; with it running,
``curl -fsS localhost:8100/healthz`` reports how it is doing.

Sample data
^^^^^^^^^^^

``samples/adr-root`` is a ready-made source tree.
It contains one example for each kind of record and each validation
finding, which makes it the quickest way to see how the indexer
reacts.
Each entry below names a file under ``samples/adr-root`` unless
stated otherwise.
``scripts/demo_setup.py`` creates two spaces:
``platform`` with the sources ``central`` and ``platform``, and
``payments`` with the source ``payments``.
The role ``reader`` may read ``platform`` only and ``adr-reviewer`` may
read and review both, so signing in as the Reader shows placeholders
for everything linked into ``payments``.
``platform`` is public and ``payments`` is private.
A signed-out visitor therefore sees the published ``platform`` ADRs
with their outcomes but no reviewer names, and a placeholder
("ADR in another space (no access)") for the ``payments`` ADR that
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
   It also carries the one link across spaces,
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
     Both sources are in the ``platform`` space.
     The central one is read first, so its file holds the UUID.
     Give the platform file a new UUID and sync again to see its entry
     clear and the file appear in the catalog.

Candidate pushes
   ``samples/candidates/`` holds push bodies, including an erratum
   candidate for a published decision.
   ``samples/push-candidate.sh`` sends them with a push token of
   ``.demo-tokens.env``: the erratum candidate goes to ``payments``, the
   others to ``platform``; see :doc:`/operator/ci-push`.

.. _test-users:

Test users
^^^^^^^^^^

``task dev`` and ``task demo`` run `Dex <https://dexidp.io>`_, a small
identity provider, with four users.
Everybody's password is ``password``:

.. list-table::
   :header-rows: 1

   * - Email
     - May
   * - ``reader@example.com``
     - read the ``platform`` space
   * - ``reviewer@example.com``
     - read both spaces and decide
   * - ``operator@example.com``
     - read and manage both spaces; administer the instance
   * - ``admin@example.com``
     - administer the instance; reads no space

The users and their roles are in
``deploy/demo/identity-provider.yaml``, the settings that connect
Adriano to it in ``deploy/demo/sign-in.env``.
Never use either in production.
To use your own provider, set ``ADRIANO_OIDC_ISSUER`` and the other
sign-in settings in ``.env``; ``task dev:backend`` then ignores the test
users.

Dex answers on http://localhost:5556, for ``task dev`` as well as for
``task demo``, so run one of the two at a time.
It accepts only the redirect URIs in its configuration: add yours when
you change a port.

To call the API from the command line, let a script sign in and print
the session cookie:

.. code-block:: sh

   cookie=$(scripts/demo_sign_in.py http://localhost:8100 admin)
   curl -b "__Host-adriano-session=$cookie" \
     http://localhost:8100/api/v1/me

Demo stack
----------

``task demo`` builds and starts the containerised stack (the database,
and the ``adriano`` image with the production web UI), waits for it to
become healthy, creates the demo spaces, waits until the samples are
indexed, and prints how to sign in.
It writes the push tokens to the gitignored ``.demo-tokens.env``.

The stack publishes Adriano on http://localhost:8180.
Sign in as one of the :ref:`test users <test-users>`.
``deploy/demo/docker-compose.yml`` adds their identity provider to the
stack.
``task demo:down`` discards the stack and its volumes.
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
   Start the database and the identity provider, migrate, then run
   backend and frontend dev servers in parallel and create the demo
   spaces.

``task dev:idp``
   Start the identity provider with the test users as the container
   ``adriano-idp`` on port 5556.

``task dev:idp:down``
   Stop it.

``task dev:backend``
   Run the FastAPI dev server with reload on port 8100, with the
   built-in runner.

``task dev:frontend``
   Run the Vite dev server on port 5173.

``task bench:seed``
   Reset and migrate the dev database (never the test database) and
   seed the deterministic synthetic benchmark corpus, by default
   20,000 records in 100 projects.
   Override with ``-- --records N --projects M``.

``task bench``
   Seed the default corpus, start a four-worker backend, sign
   in as the test user ``reader`` and run the latency benchmark
   ``backend/bench/bench.py`` at concurrency 1 and 8.
   Writes ``bench-results.json``.

``task lint``
   Run ``ruff check`` and ``ruff format --check`` in ``backend/`` and
   ESLint plus the type check in ``frontend/``.

``task test``
   Run the backend pytest suite and the frontend Vitest suite.

``task build``
   Build the production frontend bundle.

``task docs``
   Build this documentation into ``docs/_build/html``.
   Warnings are errors, as in CI.

``task docs:serve``
   Build the documentation, then serve it on http://localhost:8765.

``task demo``
   Build and start the demo stack described above.

``task demo:down``
   Stop and discard the demo stack.

