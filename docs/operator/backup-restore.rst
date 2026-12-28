Backup, restore and retention
=============================

Adriano has two things that you can't get back from anywhere else:

The PostgreSQL database
   It holds the spaces with their members, settings and sources, the
   approval history, the content of every reviewed revision, and the
   candidates pushed by CI.
   Only the published records can be read again from the sources.
The encryption key
   :envvar:`ADRIANO_ENCRYPTION_KEY` protects the secrets in the
   database.

Back up both, in different places: together they reveal the access
tokens of the sources.

Backup
------

Back up on a schedule that matches how much decision history you can
afford to lose; daily is a reasonable start.
With the bundled ``db`` service:

.. code-block:: sh

   docker compose exec db pg_dump -U adriano -d adriano \
     --format=custom --file=/tmp/adriano.dump
   docker compose cp db:/tmp/adriano.dump ./adriano-$(date +%F).dump

Replace ``adriano`` with :envvar:`ADRIANO_DB_USER` and
:envvar:`ADRIANO_DB_NAME` if you changed them.
For a managed PostgreSQL, use your provider's backups or run the same
``pg_dump`` against it.
Keep backups away from the Docker host, and test a restore now and
then.

The other settings (``.env``) and the configuration file of the runner
are not in the database; keep them in your configuration management.

The encryption key
------------------

Without the key, a restored database lacks:

- the access tokens that managers stored in Adriano: the syncs of these
  sources fail until a manager enters the token again;
- the sessions: everybody signs in again.

Everything else stays readable, and runners, agent tokens and push
tokens keep working.
Set a new key and start Adriano; there is nothing else to repair.

Restore
-------

Stop Adriano first.
A write during the restore can corrupt it or be lost.

#. Stop Adriano:

   .. code-block:: sh

      docker compose stop adriano

   On Kubernetes, scale the Deployment to zero.

#. Restore the dump:

   .. code-block:: sh

      docker compose cp ./adriano-2026-10-19.dump db:/tmp/adriano.dump
      docker compose exec db pg_restore -U adriano -d adriano \
        --clean --if-exists /tmp/adriano.dump

#. Bring the schema up to the version the running release expects
   (needed when the backup is older than the release; harmless
   otherwise):

   .. code-block:: sh

      docker compose run --rm --no-deps adriano adriano migrate

   On Kubernetes, scale the Deployment to zero first and run
   ``adriano migrate`` as a one-off job with the same image.

#. Start Adriano:

   .. code-block:: sh

      docker compose up -d

#. The published records catch up with the next sync of each source.

Never restore a backup taken by a *newer* release into an older one.

Retention
---------

The approval history and the stored content of each revision are the
audit trail.
Adriano never deletes them, and you should not either.
A space with approval history can't be deleted.

Database roles and tamper resistance
------------------------------------

The approval history table refuses changes and deletions,
so application bugs and slips cannot rewrite it.
That protection does not stop the table's **owner** or a database
superuser, who can switch it off.

The bundled stack runs the schema update and the application as the
same owning user.
That is fine for evaluation, but not tamper resistant.
For production, use two users:

- the **owner**, used only by the schema update (``adriano migrate``);
- an **application user** for Adriano that owns nothing and may
  only add to the approval history.

Create the application user once, as the owner:

.. code-block:: sql

   CREATE ROLE adriano_app LOGIN PASSWORD '<strong password>';
   GRANT CONNECT ON DATABASE adriano TO adriano_app;
   GRANT USAGE ON SCHEMA public TO adriano_app;
   GRANT SELECT, INSERT, UPDATE, DELETE
     ON ALL TABLES IN SCHEMA public TO adriano_app;
   REVOKE UPDATE, DELETE, TRUNCATE
     ON revision, decision_event FROM adriano_app;

Then give the running container the application user, set
:envvar:`ADRIANO_MIGRATE_ON_START` to ``false`` and run
``adriano migrate`` with the owner's :envvar:`ADRIANO_DATABASE_URL`
(on Kubernetes, give the ``migrate`` init container a Secret with the
owner's address; on Compose, see :doc:`deploy/docker-compose`).
Re-check the grants after every upgrade:
a table added by a new release needs its own grant,
and a missing one shows up as ``permission denied`` errors in the
application log.

Even then, the database is not cryptographic evidence:
a database administrator can still rewrite history,
and the content fingerprints Adriano stores prove which text a
decision refers to, not who wrote it or that it was ever published.
If you need tamper-evident records, export the approval history
regularly to write-once storage you control.
