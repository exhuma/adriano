Kubernetes
==========

This page deploys Adriano to Kubernetes from the example manifests
in ``deploy/kubernetes/`` of the release, using ``kubectl`` and
kustomize.
The manifests are an example to adapt, not a Helm chart.
Their YAML is checked against the Kubernetes API schemas, but they
have not been run against a particular cluster or ingress controller.

Read :doc:`index` first; it explains what you deploy, how to
register the identity provider client and which image tags exist.

Prerequisites
-------------

- A Kubernetes cluster, ``kubectl`` with the built-in kustomize
  (``kubectl apply -k``) and an ingress controller.
- A PostgreSQL database reachable from the cluster, with TLS.
- The things listed in :doc:`index`: an identity provider client and
  a record source.
- A TLS certificate for the host name, as a ``kubernetes.io/tls``
  Secret, or cert-manager to create it.

The manifests contain no namespace.
Create one and pass it to every ``kubectl`` command:

.. code-block:: sh

   kubectl create namespace adriano
   kubectl config set-context --current --namespace adriano

What the manifests create
-------------------------

``secret.yaml``, ``configmap.yaml``
   The configuration (`Configuration`_), split by process kind: the
   web, the migration and one runner per namespace.
``deployment.yaml``
   The web UI and API: two replicas and an init container that
   applies database migrations.
``runner-default.yaml``
   The ingest runner of the namespace ``default``, the one namespace
   of the example catalog.
   Every namespace with a pollable source gets its own copy
   (`Ingest runners`_).
``service.yaml``, ``ingress.yaml``
   The cluster-internal address and the public TLS entry point.
``poddisruptionbudget.yaml``
   Keeps one pod serving during node drains.
``kustomization.yaml``
   Ties them together and pins the image version.

Configuration
-------------

Secret
~~~~~~

``secret.yaml`` holds only placeholders.
Replace them with your values, or better, create the Secrets from an
external secret manager or with Sealed Secrets, so real values never
sit in Git.
There is one Secret per process kind, so that a pod sees only what it
needs: ``adriano-web``, ``adriano-migrate`` and one
``adriano-runner-<namespace>`` for every runner.
They need these keys:

.. literalinclude:: ../../../deploy/kubernetes/secret.yaml
   :language: yaml

- Keep ``sslmode=require`` (or ``verify-full``) in the database
  address when the database is outside the cluster.
- ``ADRIANO_OIDC_CLIENT_SECRET`` is the confidential client's secret.
  ``ADRIANO_SESSION_KEY`` is a Fernet key encrypting the sessions
  (:doc:`../authentication` shows how to generate one).
  Every replica must have the same key; changing it signs every user
  out.
- Add one key for every secret your catalog file names
  (:ref:`catalog-secrets`), to the Secret of the process that reads
  it.
  Push tokens (``push_tokens_env``) go to ``adriano-web``.
  The access token of a source (``token_env``) goes only to the
  Secret of the runner of the source's namespace; the web never holds
  one.
- The database URL of a runner must reach PostgreSQL directly or
  through a session-mode pooler: a runner holds a session-level
  lock and listens for notifications, which PgBouncer in transaction
  mode breaks.

ConfigMap
~~~~~~~~~

``configmap.yaml`` holds three ConfigMaps: the settings every process
shares (``adriano``), the web's own settings (``adriano-web``: the
identity provider, migrate-on-start, workers and the trusted
proxy addresses) and the catalog file
(``adriano-catalog``).
Set your identity provider values and replace the catalog with your
own (:doc:`../catalog-file`).
Never give the migration or a runner the ConfigMap ``adriano-web``: a
process that has the identity provider settings also needs the client
secret and the session key, and refuses to start without them.

.. literalinclude:: ../../../deploy/kubernetes/configmap.yaml
   :language: yaml

``ADRIANO_FORWARDED_ALLOW_IPS`` (in ``adriano-web``) is ``*`` because the
addresses of ingress controller pods change.
Adriano then trusts the ``X-Forwarded-*`` headers of every peer, so
let only the ingress controller reach the Service, for example with
a NetworkPolicy.
If your controller has fixed addresses, list them instead.
The ingress must pass the ``Host`` header through unchanged
(the default for most controllers), because sign-in and the CSRF
check compare against it.

Changes to a ConfigMap or Secret reach the pods only when they
restart:

.. code-block:: sh

   kubectl rollout restart deployment/adriano
   kubectl rollout restart deployment/adriano-runner-default

Validate the catalog before you apply it.
Save its content as ``catalog.yaml`` and run:

.. code-block:: sh

   docker run --rm \
     -e ADRIANO_CONFIG_FILE=/c/catalog.yaml \
     -e ADRIANO_DATABASE_URL=postgresql://x:x@localhost/x \
     -v "$PWD:/c:ro" ghcr.io/exhuma/adriano:<version> \
     adriano check-config

Trusting an internal certificate authority
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

If your identity provider or GitLab uses a certificate from an
internal certificate authority, give Adriano the authority's
certificate.
Adriano then trusts it in addition to the public authorities.
The certificate is public, so a ConfigMap is fine:

.. code-block:: sh

   kubectl create configmap adriano-ca --from-file=internal-ca.pem

Then uncomment the optional parts in the manifests:

- ``ADRIANO_EXTRA_CA_CERTS`` in ``configmap.yaml``.
- The ``ca`` volume and its mount in ``deployment.yaml``,
  in **both** the ``migrate`` init container and the ``adriano``
  container.
  A configured path that is not mounted stops a container at start.
- The ``ca`` volume and its mount in every runner Deployment
  (``runner-default.yaml``).

See :envvar:`ADRIANO_EXTRA_CA_CERTS`.
Do not turn off verification with :envvar:`ADRIANO_TLS_VERIFY` in
production.

Deployment
~~~~~~~~~~

.. literalinclude:: ../../../deploy/kubernetes/deployment.yaml
   :language: yaml

Migrations
   The ``migrate`` init container runs ``adriano migrate`` with the
   same image and settings before each new pod serves, and
   :envvar:`ADRIANO_MIGRATE_ON_START` is ``false`` so the serving
   containers do not repeat it.
   Several pods starting together are safe: only one applies the
   migrations while the others wait.
   Leave the setting at its default ``true`` and drop the init
   container if you prefer migrate-on-start; the lock makes that safe
   as well, but a failing migration then shows up as a crash loop of
   the serving pods instead of a failed init container.
Probes
   Start-up and liveness probes only open the port.
   Readiness calls ``/healthz``, which answers HTTP 503 while the
   database is unreachable.
   A database outage therefore takes the pods out of the Service
   without restarting them; a liveness probe on ``/healthz`` would
   restart every pod during the outage and fix nothing.
   The catalog and sign-in state in the response body never fail a
   probe; alert on those (:doc:`../health-and-logging`).
Resources
   Each worker process (:envvar:`ADRIANO_WORKERS`) needs roughly 100
   to 150 MiB of memory, plus a base.
   The example runs two workers in a pod limited to 512 MiB.
   When you raise the worker count, raise the memory limit with it,
   and keep replicas times workers within your database's connection
   limit.
Security
   The pod runs as the image's non-root user (10001) with a read-only
   root filesystem, no capabilities and the default seccomp profile.
   Only ``/tmp`` is writable.
   The catalog, and an optional internal CA, are mounted read-only.

Service and ingress
~~~~~~~~~~~~~~~~~~~

.. literalinclude:: ../../../deploy/kubernetes/service.yaml
   :language: yaml

.. literalinclude:: ../../../deploy/kubernetes/ingress.yaml
   :language: yaml

Set the ingress class, the host and the TLS Secret.
The host must match the redirect URIs you registered at the identity
provider.
Terminate TLS at the ingress; Adriano speaks plain HTTP.
Your controller may need annotations of its own, for example for a
larger request body when CI pushes large records (the limit of a push
is 1 MiB of content).

Ingest runners
~~~~~~~~~~~~~~

.. literalinclude:: ../../../deploy/kubernetes/runner-default.yaml
   :language: yaml

A runner is a long-running ``adriano runner --namespace <id>``.
It polls the namespace's sources every
:envvar:`ADRIANO_POLL_INTERVAL_MINUTES` (default 15) and whenever a
user presses "Poll now", and it is the only pod with that namespace's
source access tokens (:doc:`../polling`).

One namespace, one runner:
   Copy ``runner-default.yaml`` and its Secret for every namespace
   that has a pollable source.
   Replace ``default`` in the command, the ``adriano-namespace``
   label and the Secret name, and list the new file in
   ``kustomization.yaml``.
   Keep the object names short (``adriano-runner-<short>``); only the
   command and the label need the full namespace id.
   A namespace whose sources all take pushes needs no runner.
One replica:
   ``replicas: 1`` with the ``Recreate`` strategy.
   A second pod for the same namespace waits as a standby and takes
   over when the first stops, so scaling up adds nothing.
   Scale a runner to 0 to pause its polling.
Shutdown:
   A runner finishes the poll it is running when it is stopped, for
   up to ``terminationGracePeriodSeconds`` (300 s).
   A poll that is still running then is killed, and the next runner
   records it as ``runner_lost``.
Liveness:
   The runner has no port.
   Its heartbeat touches ``/tmp/adriano-runner-alive`` every 15
   seconds while it makes progress.
   A started runner whose loop hangs, for example a poll that has run
   for more than 30 minutes, exits with code 1 and its container
   restarts.
   The liveness probe restarts it when the file is older than 90
   seconds, which also covers a runner stuck before it started.
   There is no readiness probe and no Service.

Set :envvar:`ADRIANO_STALE_AFTER_MINUTES` to a few poll intervals.

Pod disruption budget and kustomization
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. literalinclude:: ../../../deploy/kubernetes/poddisruptionbudget.yaml
   :language: yaml

.. literalinclude:: ../../../deploy/kubernetes/kustomization.yaml
   :language: yaml

The ``images`` entry sets the version of the Deployment, its init
container and every runner in one place.
Replace the placeholder with the release you deploy.
Use a full version, not a channel such as ``stable``: a channel tag
moves, so a pod restart could silently run a newer release whose
database changes cannot be undone.

Bring-up
--------

#. Edit the manifests as described above.
#. Apply everything:

   .. code-block:: sh

      kubectl apply -k deploy/kubernetes

#. Wait for the rollout:

   .. code-block:: sh

      kubectl rollout status deployment/adriano

   If the pods stay in ``Init``, read the migration log:
   ``kubectl logs deployment/adriano -c migrate``.
#. Wait for the first poll, so the catalog has content.
   Each runner polls its namespace when it starts:

   .. code-block:: sh

      kubectl rollout status deployment/adriano-runner-default
      kubectl logs deployment/adriano-runner-default

   See :doc:`../polling` for what ``partial`` and ``failed`` mean.
#. If CI should push candidates, hand out the push tokens
   (:doc:`../ci-push`).

Verification
------------

#. Pods are ready, the web and one runner per namespace:

   .. code-block:: sh

      kubectl get pods

#. The health endpoint answers:

   .. code-block:: sh

      curl -fsS https://adriano.example.com/healthz

   A healthy production deployment answers:

   .. code-block:: json

      {"status": "ok", "database": "ok", "config": "ok",
       "namespaces": 2, "policies": "ok", "registrations": "synced",
       "runners": "ok", "auth": "oidc", "version": "2026.10.1"}

   ``version`` is the release you pinned.
   ``runners`` must be ``ok``: every namespace with a pollable source
   has a runner that checked in (:doc:`../health-and-logging`).
   ``auth`` must be ``oidc``; a value containing ``dev`` means the
   development sign-in is active and must be fixed
   (:doc:`../authentication`).
#. Open the web UI and sign in with a user whose role has
   ``read`` on a namespace.
#. Check the catalog file inside a running pod:

   .. code-block:: sh

      kubectl exec deployment/adriano -- adriano check-config

   In a runner pod, also check that its namespace's secrets are set
   (names only, never values):

   .. code-block:: sh

      kubectl exec deployment/adriano-runner-default -- \
        adriano check-config --namespace default

Upgrade and rollback
--------------------

An upgrade may change the database schema, and a schema change cannot
be undone by going back to the old image.
Back up the database first (:doc:`../backup-restore`).
Then:

#. Change ``newTag`` in ``kustomization.yaml`` to the new version.
#. ``kubectl apply -k deploy/kubernetes``.
   The init container applies the migrations, then the rolling update
   replaces the pods one by one.
   Pods of the old release keep serving until the new ones are ready,
   so run a release that changes the schema in a maintenance window:
   the old release may not work against the new schema.
#. Verify as above.

To roll back, set ``newTag`` back and apply again, or run
``kubectl rollout undo deployment/adriano`` (the runners keep the
new version until you apply the old tag).
That works only while the release you left did not change the
schema.
Migrations only go forward: if the release did change it, restore the
backup taken before the upgrade (:doc:`../backup-restore`) and then
deploy the previous version.
:doc:`../upgrades` has the details.

Several replicas
----------------

Adriano keeps no state between requests, so you can raise
``replicas`` freely; see :doc:`../scaling` for what to watch.
