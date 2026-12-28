Health checks and logs
======================

The health endpoint
-------------------

``GET /healthz`` needs no sign-in and returns no records or secrets.
It is reachable on the same address as the web UI
(``https://<your Adriano address>/healthz``) and directly on the
container's port 8000.

.. code-block:: json

   {"status": "ok", "database": "ok", "runners": "ok",
    "version": "2026.10.1"}

The HTTP status is **200** while the database is reachable and
**503** when it is not.
Only the database decides the HTTP status: a missing runner is
reported in the body, because restarting the container would not fix
it.
Wire readiness checks to the HTTP status, and alert on ``runners``.
Do not use it as a liveness check: restarting a container does not
bring the database back.

``status``
   ``ok``, or ``degraded`` when the database is unreachable.
``database``
   ``ok`` or ``unavailable``.
``runners``
   ``ok``, or ``waiting`` when a source has been waiting for a runner
   for more than five minutes: no runner is running, or none of them
   can read that source.
   The Sources page names the source.
   ``null`` when the database is unreachable.
``version``
   The release the container runs (``dev`` for a local build).
   Use it to confirm that a rollout reached every replica.

The web UI reads the same endpoint and shows a notice when Adriano is
unreachable.

Container health check
----------------------

The image declares a health check that calls ``/healthz`` every 10
seconds; the container is unhealthy when it fails (that is, when the
database is unreachable).
Kubernetes ignores this check and uses probes instead; the example in
:doc:`deploy/kubernetes` explains which probe uses which check.
Compose only reports an unhealthy container and does not restart it.

Check the state with ``docker compose ps`` or
``docker inspect --format='{{.State.Health.Status}}' <container>``.

Logs
----

The container logs to standard output and standard error;
nothing is written to files inside the container.
Collect them with your container platform's log driver:

.. code-block:: sh

   docker compose logs -f adriano

Each line of Adriano has the time, the level, the part that wrote it, the
message and then the details as ``name=value``.

Secret values (tokens, passwords) are never logged.

Log lines worth alerting on:

``Identity provider refused the client``
   The client ID or secret is wrong.
   Nobody can sign in.
``Identity provider has another issuer than configured``
   :envvar:`ADRIANO_OIDC_ISSUER` differs from the address the provider
   gives itself.
   Nobody can sign in.
``Identity provider request failed``
   The provider did not answer or answered with an error.
``Sync finished``
   A sync failed.
   A manager sees the reason on the Sources page.
``Job finished``
   The built-in runner writes one line for every sync, with the space,
   the state and the number of problems.
``Built-in runner stopped``
   Adriano starts it again.
   If it keeps stopping, the lines before name the reason.
``Runner token refused``
   A runner that was deleted, or one with a wrong token, still asks for
   work.

A runner of your own writes a log of its own.
