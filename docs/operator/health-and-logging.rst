Health checks and logs
======================

The health endpoint
-------------------

``GET /healthz`` needs no sign-in and returns no records or secrets.
It is reachable on the same address as the web UI
(``https://<your Adriano address>/healthz``) and directly on the
container's port 8000.

.. code-block:: json

   {"status": "ok", "database": "ok", "config": "ok",
    "namespaces": 2, "policies": "ok", "registrations": "synced",
    "runners": "ok", "auth": "oidc", "version": "2026.10.1"}

The HTTP status is **200** while the database is reachable and
**503** when it is not.
Only the database decides the HTTP status:
configuration problems and missing ingest runners are reported in the
body but keep the answer at 200, because restarting the web container
would not fix them.
Wire readiness checks to the HTTP status, and alert on the body
fields.
Do not use it as a liveness check: restarting a container does not
bring the database back.

``status``
   ``ok``, or ``degraded`` when the database is unreachable.
``database``
   ``ok`` or ``unavailable``.
``config``
   The catalog file: ``ok``, ``missing`` (not found) or ``invalid``
   (cannot be read or parsed).
   Problems inside an otherwise readable file do not show here;
   run ``adriano check-config``.
``namespaces``
   The number of configured namespaces.
   ``0`` means no source can be registered.
   The endpoint is public, so it never lists their ids.
``policies``
   ``ok``, or ``problems`` when some namespace has no valid approval
   policy.
   Decisions are refused in such a namespace; run
   ``adriano check-config`` to see which.
``registrations``
   Whether the sources from the catalog file are stored:
   ``synced``; ``skipped`` (the catalog file could not be loaded at
   start-up); or ``failed`` (the database was unreachable at
   start-up).
   Until it reads ``synced``, CI pushes answer 503
   ``registrations_not_synced``.
   After ``failed``, the next push stores the sources once the
   database is back (at most one try every 30 seconds), and so does
   the next restart; the value then changes to ``synced``.
   After ``skipped``, fix the file and restart the container.
   The ingest runners and ``adriano poll`` are not affected: they
   store the sources of their namespace themselves.
``runners``
   Whether every namespace that has a source to poll has a live
   ingest runner (``adriano runner --namespace <id>``), which runs
   its scheduled polls and the polls requested with **Poll now**:
   ``ok`` when each of them has one (also when no namespace has a
   source to poll); ``none`` when none of them has one; ``stale``
   when only some have one.
   A runner is live while its heartbeat is less than a minute old;
   a stopped runner does not count.
   ``null`` when Adriano cannot tell: the catalog file was not loaded,
   the database could not be read, or start-up did not finish.
   The endpoint is public, so it never names the namespaces.
   The Sources page shows a signed-in user the runner of each
   namespace they can read or operate, and
   ``GET /api/v1/sources/runners`` returns the same detail: its state,
   its last heartbeat, its next poll and its newest jobs.
   Alert on ``runners`` other than ``ok``, and on ``null`` for longer
   than a restart takes.
``auth``
   Which sign-in methods the API accepts:
   ``oidc`` (production), ``unconfigured`` (nobody can sign in),
   or ``dev`` / ``oidc+dev``, which mean the development sign-in is
   active and **must never be seen in production**
   (see :doc:`authentication`).

``version``
   The release the container runs (``dev`` for a local build).
   Use it to confirm that a rollout reached every replica.

Any field reading ``unknown`` means Adriano did not finish its
start-up; check its log.

The web UI reads the same endpoint.
When Adriano is degraded or unreachable, or the catalog file or
an approval policy has a problem, it shows a notice in the app bar.

Container health check
----------------------

The image declares a health check that calls ``/healthz`` every 10
seconds; the container is unhealthy when it fails (that is, when the
database is unreachable).
Kubernetes ignores this check and uses probes instead; the example in
:doc:`deploy/kubernetes` explains which probe uses which check.
An ingest runner serves no port, so the Compose file replaces the
check of its services with one on the heartbeat file the runner
touches (:doc:`polling`).
Compose only reports an unhealthy container and does not restart it;
a runner whose loop hangs exits by itself, and the restart policy
starts it again.

Check the state with ``docker compose ps`` or
``docker inspect --format='{{.State.Health.Status}}' <container>``.

Logs
----

The container logs to standard output and standard error;
nothing is written to files inside the container.
Collect them with your container platform's log driver:

.. code-block:: sh

   docker compose logs -f adriano runner-platform

Secret values (tokens, passwords) are never logged;
messages name the environment variable instead.

Log lines worth alerting on:

``authentication is not configured``
   Nobody can sign in; set :envvar:`ADRIANO_OIDC_AUTHORITY`.
``DEV AUTH ENABLED`` or ``dev auth is active``
   The development sign-in is on.
   Never acceptable in production.
``catalog config <location>: <message>``
   A problem in the catalog file, logged at start-up (as an error
   when something is disabled, else as a warning).
``source registrations not synced``
   The database was unreachable at start-up, or when a push tried
   again.
   Pushes are refused until a try succeeds
   (``source registrations synced on retry``).

An ingest runner logs when it starts and stops, which jobs it
recovered from a lost runner (``job(s) of a lost runner failed``) and
what went wrong with a poll.
``adriano poll`` prints its results to standard output and its
warnings and errors to standard error.
Keep both (see :doc:`polling`).
