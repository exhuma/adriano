Running several replicas
========================

Adriano keeps no state of its own between requests;
everything lives in the database, including the sign-in sessions,
so a user stays signed in whichever replica answers.
All replicas need the same :envvar:`ADRIANO_ENCRYPTION_KEY`.
You can run as many replicas of the one image as you need behind a
load balancer.

What is safe
------------

Concurrent polls
   Two polls of the same registration never corrupt it: the second one
   waits until the first has written its result.
   Polls of different registrations run independently.
"Poll now"
   Any replica accepts the request and stores it as a job; the
   namespace's runner runs it, whichever replica received it.
   A replica that restarts loses no request.
Concurrent decisions
   If two reviewers decide the same revision at the same moment,
   the first decision is recorded and the second reviewer gets an
   "already decided" answer (HTTP 409); nothing is overwritten.
Sign-in
   Sessions live in the database, so no sticky sessions are needed.

What you must take care of
--------------------------

- Schema updates are safe with many replicas: they run under a
  database lock, so replicas starting together apply them once
  (:doc:`upgrades`).
  On Kubernetes the example runs them in an init container of the
  Deployment (:doc:`deploy/kubernetes`).
- Every replica reads the catalog file at start-up.
  Give all replicas the same file and the same secrets, and restart
  all of them after a change; otherwise replicas disagree about
  sources, namespaces and grants.
- Each replica runs :envvar:`ADRIANO_WORKERS` worker processes
  (and needs memory for each),
  and each worker keeps its own database connections.
  Keep replicas times workers within your database's connection
  limit.
- Run one ingest runner per namespace, not one per replica
  (:doc:`polling`).
  A second runner of a namespace only waits as a standby.
  Runners are a separate scaling dimension: adding web replicas does
  not add polling capacity, and a runner needs a direct or
  session-mode database connection.
- Restarting a runner during a poll stops the poll at the end of its
  stop timeout; the registration keeps its previous content, the job
  is recorded as ``runner_lost``, and the next poll catches up.
- Give every runner a restart policy for processes that exit: a
  runner whose loop hangs exits with code 1 by itself.
