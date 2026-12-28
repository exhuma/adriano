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
   The configuration (`Configuration`_) of the web, of the migration
   and of the built-in runner.
``deployment.yaml``
   The web UI and API: two replicas and an init container that
   applies database migrations.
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
There are two Secrets, so that the migration sees only what it needs:
``adriano-web`` and ``adriano-migrate``.
They need these keys:

.. literalinclude:: ../../../deploy/kubernetes/secret.yaml
   :language: yaml

- Keep ``sslmode=require`` (or ``verify-full``) in the database
  address when the database is outside the cluster.
- ``ADRIANO_OIDC_CLIENT_SECRET`` is the confidential client's secret.
  ``ADRIANO_ENCRYPTION_KEY`` encrypts the secrets in the database
  (:doc:`../authentication` shows how to generate one).
  Every replica must have the same key.
- Add one key for every access token that the configuration of the
  runner names in ``token_env``.

ConfigMap
~~~~~~~~~

``configmap.yaml`` holds three ConfigMaps: the settings that the web
and the migration share (``adriano``), the web's own settings
(``adriano-web``) and the configuration file of the built-in runner
(``adriano-runner``, :doc:`../sources`).
Set your identity provider values, and the servers and tokens your
sources need.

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

Trusting an internal certificate authority
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

If your identity provider or a source uses a certificate from an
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

See :envvar:`ADRIANO_EXTRA_CA_CERTS`.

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
   A missing runner in the response body never fails a probe; alert on
   it (:doc:`../health-and-logging`).
Resources
   Each worker process (:envvar:`ADRIANO_WORKERS`) needs roughly 200
   MiB of memory, with the built-in runner it starts.
   The example runs two workers in a pod limited to 512 MiB.
   When you raise the worker count, raise the memory limit with it,
   and keep replicas times workers within your database's connection
   limit.
Security
   The pod runs as the image's non-root user (10001) with a read-only
   root filesystem, no capabilities and the default seccomp profile.
   Only ``/tmp`` is writable.
   The runner clones repositories into ``/tmp`` for the time of a
   sync, so give it enough room for the largest one.
   The runner's configuration, and an optional internal CA, are
   mounted read-only.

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

Folders and runners of your own
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

For folder sources, add a volume with the folders to the ``adriano``
container and name them in ``runner.toml``.
To read the sources from elsewhere, or with separate secrets, run a
runner of your own and set :envvar:`ADRIANO_BUILT_IN_RUNNER` to
``false`` (:doc:`../sources`).

Pod disruption budget and kustomization
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. literalinclude:: ../../../deploy/kubernetes/poddisruptionbudget.yaml
   :language: yaml

.. literalinclude:: ../../../deploy/kubernetes/kustomization.yaml
   :language: yaml

The ``images`` entry sets the version of the Deployment and its init
container in one place.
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
#. Sign in and create the first space (:doc:`/user/spaces`) with its
   sources (:doc:`/user/space-sources`).
#. If CI should push candidates, create the push tokens
   (:doc:`../ci-push`).

Verification
------------

#. The pods are ready:

   .. code-block:: sh

      kubectl get pods

#. The health endpoint answers:

   .. code-block:: sh

      curl -fsS https://adriano.example.com/healthz

   A healthy production deployment answers:

   .. code-block:: json

      {"status": "ok", "database": "ok", "runners": "ok",
       "version": "2026.10.1"}

   ``version`` is the release you pinned.
#. Open the web UI and sign in.
#. Open the Sources page as a manager of a space.
   A few minutes after you added a source, it shows the status OK.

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
``kubectl rollout undo deployment/adriano``.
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
