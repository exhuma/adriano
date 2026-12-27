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

Syncs
   Every replica starts its own built-in runners, and they share the
   work: one runner takes a sync, the others take the next.
   When a replica stops during a sync, another runner starts it over.
   Syncs of the same space wait for each other when they write.
"Sync now"
   Any replica accepts the request and stores it; it survives a
   restart.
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
- Give all replicas the same settings, and the same configuration file
  and folders of the runner.
- Each replica runs :envvar:`ADRIANO_WORKERS` worker processes
  (and needs memory for each),
  and each worker keeps its own database connections.
  Keep replicas times workers within your database's connection
  limit.
