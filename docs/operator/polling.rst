Polling sources
===============

Adriano does not watch sources by itself.
A *poll* reads every registration with ``poll`` in its ``intake``,
picks up new, changed and removed records, and stores the result.
You schedule polls outside Adriano, and operators can start one from
the web UI at any time.

Only files that changed since the last poll are downloaded again,
so frequent polls are cheap.

Scheduling polls
----------------

Run ``adriano poll --namespace <id>`` on a schedule, once for every
namespace, as a one-off command next to the running container.
Every 15 minutes is a reasonable start; set
:envvar:`ADRIANO_STALE_AFTER_MINUTES` to a few poll intervals.

cron on the Docker host
~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: text

   */15 * * * * docker compose -f /opt/adriano/docker-compose.yml exec -T adriano adriano poll --namespace platform >> /var/log/adriano-poll.log 2>&1

Add one line per namespace.
``-T`` is needed because cron has no terminal.

Kubernetes ``CronJob``
~~~~~~~~~~~~~~~~~~~~~~

Run the Adriano image with the command
``["adriano", "poll", "--namespace", "<id>"]``, one ``CronJob`` per
namespace, with the same environment, secrets and catalog file mount
as the Deployment.
Set ``concurrencyPolicy: Forbid`` so a slow poll is not overlapped
by the next one.
The example in :doc:`deploy/kubernetes` does exactly this.

Polling one registration
~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: sh

   docker compose exec adriano \
      adriano poll --namespace platform --source central

Exit codes
~~~~~~~~~~

``0``
   Every registration polled cleanly (``ok``).
``1``
   At least one registration was ``partial``, ``failed`` or
   ``disabled``.
``2``
   Usage error (``--namespace`` missing or not configured, the catalog
   file did not load, or a ``--source`` that is not a registration of
   the namespace) or the database is unreachable.

Alert on anything but ``0``.
The output prints one line per registration with its counts and the
problems found.

"Poll now" in the web UI
------------------------

Users with the ``operate`` permission on a namespace see "Poll now"
next to each registration of that namespace, and "Poll all" on the
Sources page polls the registrations of the namespaces they operate.
A user who can only ``read`` a namespace sees its registrations
without the buttons.
The poll runs in the background; the page refreshes itself a few
times afterwards.
For a long poll, reload the page later to see the final result.
A poll requested while another one is writing the same registration
waits for it, so overlapping polls are safe.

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
   credentials, missing folder) or the result could not be saved.
   **The previously indexed content is kept unchanged.**
``disabled``
   The registration is switched off because of a configuration
   problem; it is not polled.
``never``
   Not polled yet.

A failure in one registration never affects the others.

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
