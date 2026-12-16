0029: One ingest runner per namespace
=====================================

:Status: Accepted; supersedes :doc:`0008-external-poll-job` and amends
   :doc:`0009-single-config-file`, :doc:`0020-single-image`,
   :doc:`0022-backend-for-frontend-session` and
   :doc:`0024-not-indexed-list`.
:Date: 2026-12-14

Context
-------

:doc:`0008-external-poll-job` ran the poll as ``adriano poll`` from
cron or a Kubernetes ``CronJob``, one command for the whole catalog.
That process, and so the one pod or cron entry that started it, held
the access token of every namespace's sources.
The web held them too: it read every ``token_env`` at start-up and
opened the adapters itself for "Poll now".
After :doc:`0027-namespaces` a namespace is the unit of access, but a
leaked token or a compromised poller still reached every namespace's
sources.

The scheduling was also invisible.
A user who pressed "Poll now" got a 202 and a page that refreshed a few
times; nothing said whether the poll ran, waited or was lost.
An operator could not tell from Adriano whether the cron job had run
at all.

Decision
--------

Every namespace with a pollable source has its own long-running
*ingest runner*, ``adriano runner --namespace <id>``.
A runner holds only the secrets of its namespace's sources.
The web holds no source access token and opens no adapter.
It starts jobs and shows their state.
A runner wakes on a notification when someone presses "Poll now", and
otherwise polls on a schedule.
It replaces cron and the ``CronJob``.

Database rights stay shared: every runner and the web use database
users with the same rights (see Consequences).

The decisions inside that design:

#. **Secrets are read lazily.**
   Loading the configuration reads no secret from the environment.
   The GitLab opener reads ``token_env`` when it opens an adapter.
   An empty or missing value is the source error
   ``token_env_missing``, whose message names the variable and never
   a value.
   The poll fails with that problem; the registration stays enabled,
   so a push to it keeps working.
   Each binding lists the variables it needs (``required_env``) so
   ``check-config`` can report them.
#. **The web has no openers.**
   The web loads the catalog without openers.
   It keeps every binding, so "pollable" means the same in the web
   and in a runner, but a binding has nothing to open an adapter
   with, and poll code that meets one fails with a source error.
#. **The command line.**
   A bare ``adriano`` prints the help and exits 2.
   ``adriano runner --namespace X`` exits 2 when the configuration
   does not load or ``X`` is not configured, 0 after SIGTERM once the
   current job is done, and 1 when it loses its database connection.
   ``adriano poll --namespace X [--source ID]`` runs one job on the
   runner's code path and keeps its exit codes 0, 1 and 2; while a
   runner holds the namespace it exits 2 and points to "Poll now".
   ``adriano check-config --namespace X`` lists the registrations of
   ``X`` and, for each, whether every variable it needs is set (names
   only); it exits 1 when ``X`` is unknown, the file has errors, or an
   enabled pollable registration lacks a secret.
#. **Ingest is scoped to a namespace.**
   Syncing the registrations of ``X`` takes a lock of its own, upserts
   only rows that already belong to ``X`` (a moved id is never taken
   over from another namespace) and disables only the unlisted rows of
   ``X``.
   A poll, its removal of vanished records and its release of holders
   stay inside the namespace.
   The web keeps syncing every configured namespace, one unit of work
   each.
   A namespace removed from the file is neither synced nor cleared.
#. **Sessions are purged on sign-in only.**
   ``adriano poll`` does not purge them.
#. **Jobs.**
   A poll is a row in ``poll_job``: a namespace, one source or the
   whole namespace, who or what asked for it (``api``, ``cli`` or
   ``schedule``), and its state (``pending``, ``running``, ``done`` or
   ``failed``).
   Only one pending job exists per namespace and source; asking again
   returns it, and a pending whole-namespace job absorbs a request for
   one source.
   The requester is stored as a display name only.
   Finished jobs are kept for seven days and pruned by the
   namespace's own runner.
#. **Wake-up.**
   Enqueueing a job sends ``pg_notify`` on the channel
   ``adriano_poll_job`` with the namespace id as payload, inside the
   same transaction.
   There is no trigger.
#. **One runner per namespace.**
   A session advisory lock on a dedicated connection, keyed by the
   namespace, makes the runner the leader; a second process for the
   namespace waits as a standby and retries.
   The same connection listens for the notification.
   A runner therefore needs a direct or session-mode database
   connection.
#. **The loop.**
   On start-up a runner waits for the schema head, takes the lease,
   syncs its namespace, marks jobs left ``running`` by a previous
   runner as failed (``runner_lost``), registers itself, listens and
   enqueues a scheduled poll.
   Then it claims the oldest pending job with ``FOR UPDATE SKIP
   LOCKED``, runs it and finishes it; when nothing is pending it
   waits for a notification, with a 30-second fallback.
   It checks the job against its own configuration when it claims it,
   so an unknown or unpollable source fails the job.
#. **Fenced writes.**
   A runner whose lease connection drops may still be collecting
   while a standby takes the lease, recovers the job and polls again.
   So every transaction that writes for a job first checks the lease
   and locks the job's row (``SELECT ... FOR UPDATE``), and writes
   nothing unless the job is still ``running`` and claimed by this
   runner.
   Recovery updates the same row, so it waits for a write in
   progress, and every later write of the former leader finds the job
   failed.
   The former leader then stops with a lost lease.
#. **The schedule.**
   The next scheduled poll is due one interval after the last
   whole-namespace job finished, by the database clock.
   ``ADRIANO_POLL_INTERVAL_MINUTES`` sets the interval (default 15);
   0 polls on request only, plus the poll at start-up.
#. **Heartbeat and liveness.**
   A thread writes the runner's heartbeat and touches
   ``/tmp/adriano-runner-alive`` every 15 seconds, but only while the
   main loop is healthy: it made progress in the last minute, or its
   current job started less than 30 minutes ago.
   A longer job counts as hung.
   When the thread finds the loop unhealthy it withholds the
   heartbeat, logs at critical level and ends the process with exit
   code 1, since the stuck main thread cannot unwind; PostgreSQL
   releases the lease with the dropped connections, the orchestrator
   restarts the exited runner and the next leader fails the job with
   ``runner_lost``.
   Exiting does not depend on an orchestrator that restarts unhealthy
   containers, which a Compose restart policy does not.
   There is no separate job timeout.
   A runner counts as alive when it has not stopped and its heartbeat
   is less than 60 seconds old, which the database computes so clock
   skew between hosts does not matter.
#. **API.**
   ``POST /api/v1/ns/{namespace}/sources/jobs`` starts a job (202 and
   a ``Location``), ``GET .../jobs/{job_id}`` reads one, and
   ``GET /api/v1/sources/runners`` reports every visible namespace's
   runner and newest jobs.
   A namespace the caller cannot see answers like an unknown one.
   The routes ``POST /api/v1/sources/poll`` and
   ``POST /api/v1/sources/{id}/poll`` are removed without an alias.
#. **Health.**
   ``/healthz`` gains ``runners``: ``ok`` when every namespace with a
   pollable source has a live runner (also when none has one),
   ``none`` when none of them has, ``stale`` otherwise, and null when
   it cannot be computed.
   It never changes the status code and names no namespace.
#. **Deployment.**
   Compose keeps the web as ``adriano`` and adds one runner service
   per namespace, each with its own env file.
   Kubernetes drops the ``CronJob`` and runs one Deployment per
   namespace (one replica, ``Recreate``), with a ConfigMap and Secret
   split into the web's, the migration's and each runner's.
   A runner is never given the web's sign-in settings.
   ``task demo`` waits for ``runners: ok`` instead of polling by hand.
#. **Removed namespaces.**
   ``adriano runner --namespace`` for a namespace that is no longer
   configured exits 2.
   The namespace keeps its rows, hidden by deny-by-default; nothing
   clears them.

Consequences
------------

* A runner's process holds only its namespace's source secrets.
  A leaked token or a compromised runner reaches only the sources
  of its own namespace, and the web, which faces users, holds
  no source token at all.
* Database rights are shared.
  Every runner and the web connect with rights over the whole
  schema, and a runner's code scopes its own writes but the database
  does not enforce it.
  A compromised runner can read and write other namespaces' rows.
  That is a known limit of this design, not a goal; per-namespace
  database roles would be a separate decision.
* Push tokens stay in the web, which resolves them at start-up.
  A runner loads the catalog without resolving them, so it never
  reads a push token's environment variable.
  Moving them is a separate change (issue #22).
* Cron and the ``CronJob`` are gone.
  Operators run one long-lived process per namespace and scale it to
  zero to pause polling.
* Runners cannot sit behind PgBouncer in transaction mode: the lease
  is a session advisory lock and the wake-up is ``LISTEN``.
  The web is not affected.
* "Poll now" has a visible outcome: a job moves through ``pending``,
  ``running`` and ``done`` or ``failed``, and the Sources page says
  when no runner is checked in.
* A job is lost only when its runner dies; the next runner marks it
  failed.
  A job that outlasts the termination grace period is treated the
  same way.
* A removed namespace keeps its rows.
  An operator who wants them gone deletes them in the database.
* A missing secret is a failed poll, not a configuration error:
  the problem shows on the Sources page next to the registration, and
  the fix is the runner's environment, followed by a restart.
