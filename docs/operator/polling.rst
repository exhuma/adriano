Polling sources
===============

Adriano does not watch sources by itself.
A *poll* reads every registration with ``poll`` in its ``intake``,
picks up new, changed and removed records, and stores the result.
Polls are run by *ingest runners*, long-running processes that belong
to a namespace, and users with the ``operate`` permission can ask for
one from the web UI at any time.

Only files that changed since the last poll are downloaded again,
so frequent polls are cheap.

Ingest runners
--------------

Run one ingest runner, ``adriano runner --namespace <id>``, for every
namespace that has a registration with ``poll`` in its ``intake``.
A runner:

- polls the whole namespace when it starts, and then every
  :envvar:`ADRIANO_POLL_INTERVAL_MINUTES` minutes (default ``15``),
  counted from the end of its last poll of the whole namespace;
- runs a poll requested with "Poll now" within a few seconds;
- holds only the secrets of its own namespace's sources (the access
  token a source names in ``token_env``).

The web holds no source access token and reads no source.
It records a request as a *job* in the database and shows the job's
state; the runner picks the job up.
Runners of different namespaces do not affect each other.
Set :envvar:`ADRIANO_STALE_AFTER_MINUTES` to a few poll intervals.

Compose runs one runner service per namespace
(:doc:`deploy/docker-compose`), and Kubernetes one Deployment per
namespace (:doc:`deploy/kubernetes`).
Put a namespace's source access tokens, and its
:envvar:`ADRIANO_POLL_INTERVAL_MINUTES`, in that runner's environment
only.
``adriano check-config --namespace <id>`` lists the variables a
runner needs and whether they are set (:doc:`cli`).

A namespace whose registrations all take pushes needs no runner.
A namespace removed from the catalog file has no runner; its records
stay in the database, hidden, and nothing clears them.

Start, stop and pause
~~~~~~~~~~~~~~~~~~~~~

A runner finishes the poll it is running when it receives SIGTERM, so
give it a stop timeout longer than one poll of its namespace.
A poll still running after the timeout is killed and recorded as
failed (``runner_lost``) by the next runner.
To pause a namespace's polling, stop its runner or scale it to 0.
Jobs requested meanwhile wait and run when a runner starts.

One runner at a time
~~~~~~~~~~~~~~~~~~~~

A runner holds a lock in its database session for the namespace.
A second runner for the same namespace waits as a standby, tries
again every 30 seconds and takes over when the first one stops.
Connect runners to PostgreSQL directly or through a pooler in session
mode; a pooler in transaction mode (PgBouncer
``pool_mode = transaction``) breaks both the lock and the
notification a runner waits on.

Health of a runner
~~~~~~~~~~~~~~~~~~

A runner writes a heartbeat to the database and touches
``/tmp/adriano-runner-alive`` every 15 seconds while it works
normally.
Both stop when the runner is stuck, for example on a database that
does not answer, or when one poll runs for more than 30 minutes.
A started runner then exits with code 1 by itself, and a restart
policy (``restart: unless-stopped`` in the Compose example, the
Deployment in Kubernetes) starts it again.
A runner that still waits for the schema or the lock only lets the
file go stale: restart a runner whose file is older than a minute and
a half; the Kubernetes example's liveness probe does so.

The runner's state is visible in three places:

- the Sources page, with a chip per namespace
  (:doc:`/user/sources-page`);
- ``GET /api/v1/sources/runners``, for the namespaces the caller can
  see;
- the ``runners`` field of ``/healthz``
  (:doc:`health-and-logging`).

Polling one registration
~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: sh

   docker compose exec runner-platform \
      adriano poll --namespace platform --source central

``adriano poll`` runs one job the way the runner does, for a
namespace without a running runner: for tests, or to poll once
without a long-running process.
While a runner holds the namespace, it exits with ``2`` and tells you
to use "Poll now" instead.

Exit codes
~~~~~~~~~~

``0``
   Every registration polled cleanly (``ok``).
``1``
   At least one registration was ``partial``, ``failed`` or
   ``disabled``, or the ``--source`` registration cannot be polled.
``2``
   Usage error (``--namespace`` missing or not configured, the catalog
   file did not load, a ``--source`` that is not a registration of
   the namespace, or a runner holds the namespace) or the database is
   unreachable.

The output prints one line per registration with its counts and the
problems found.
A runner has no exit code per poll; alert on the job state and on
``runners`` in ``/healthz`` instead.

"Poll now" in the web UI
------------------------

Users with the ``operate`` permission on a namespace see "Poll now"
next to each registration of that namespace, and "Poll all" on the
Sources page requests one job for every namespace they operate.
A user who can only ``read`` a namespace sees its registrations
without the buttons.

A request is a poll job with one of these states:

``pending``
   Waiting for the namespace's runner.
   Another request for the same registration, or for the whole
   namespace, is answered with this job instead of creating a second
   one.
   A request for the whole namespace that is already pending covers
   a request for one registration of it.
``running``
   A runner is polling.
``done``
   The poll finished; its outcome lists every registration with its
   poll status.
``failed``
   The job could not run.
   Its ``error`` carries a ``code`` and a message:
   ``runner_lost`` when the runner stopped or died while running it,
   ``source_not_found`` when the registration is not in the runner's
   catalog file, ``not_pollable`` when it is disabled or has no
   poll intake, and ``internal_error`` for an unexpected error (see
   the runner's log).

A job waits while no runner is checked in, and the Sources page says
so; it runs as soon as a runner starts.
Finished jobs are kept for 7 days.
A poll that meets another poll writing the same registration waits
for it, so overlapping polls are safe.

The routes are ``POST /api/v1/ns/<namespace>/sources/jobs`` (202 with
a ``Location`` header) and ``GET /api/v1/ns/<namespace>/sources/jobs/<id>``;
see :doc:`/developer/http-api`.

.. figure:: /_static/screenshots/sources-operator-ok.png
   :alt: The Sources table with one filesystem source marked OK, with
         Poll now and Poll all buttons.

   The Sources page as seen by an operator.

Poll results
------------

Each registration ends a poll with one of these statuses, shown on
the Sources page:

``ok``
   Everything was listed and read.
``partial``
   Some projects or files could not be listed or read.
   Everything that was read is stored;
   nothing is removed for the parts that could not be listed.
``failed``
   The source could not be listed at all (unreachable, bad
   credentials, missing folder, an access token whose environment
   variable the runner does not have) or the result could not be
   saved.
   **The previously indexed content is kept unchanged.**
``disabled``
   The registration is switched off because of a configuration
   problem; it is not polled.
``never``
   Not polled yet.

A failure in one registration never affects the others.

A missing access token is the poll problem ``token_env_missing``.
Its message names the variable, never a value.
The registration stays enabled and keeps receiving pushes.
Set the variable in the environment of the namespace's runner,
restart the runner and poll again.

What users see after a failed or partial poll
---------------------------------------------

Records stay browsable.
Record pages of the affected registration show a banner saying the
content may be out of date.
The same banner appears when the last successful poll is older than
:envvar:`ADRIANO_STALE_AFTER_MINUTES`.

.. figure:: /_static/screenshots/record-stale-banner.png
   :alt: A record page with a warning banner saying the last poll of
         the source failed and the content may be out of date.

   A record page after its source failed to poll.

Operators see the problem and a suggested fix below the
registration on the Sources page:

.. figure:: /_static/screenshots/sources-poll-failed.png
   :alt: The Sources table with a red Failed status and a message
         below the row explaining the source could not be reached and
         how to fix it.

   A failed poll on the Sources page.

Fix the cause (credentials, network, mount, permissions), then
poll again.
The banner disappears with the next ``ok`` poll.

Moved files and duplicate UUIDs
-------------------------------

A record belongs to the ``uuid`` in its file, not to the file's
location.
When a poll finds a UUID in a new place, because the file was moved,
renamed or transferred to another project or registration of the
same namespace, the record
moves with it and keeps its page address, its history and its
approvals.

The file already indexed under a UUID keeps it.
A second file of the same namespace with the same UUID is not indexed
and appears in the :doc:`not-indexed list <not-indexed>`.
A file gives up its UUID only when a complete listing no longer has
the file, or when the file now carries another UUID or none.
A file that could not be read keeps its UUID until it can be read
again.
When two new files claim one UUID in the same poll, the registration
listed first in the catalog file wins, then the project, then the path.

When records are removed
------------------------

A published record is removed from the catalog only when a poll
listed its project completely and the file was no longer there, or
the file no longer carries its UUID.
Candidates pushed by CI are never removed by a poll.
Approval history is never removed.
