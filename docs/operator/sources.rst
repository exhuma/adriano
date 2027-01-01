Sources and runners
===================

A *source* is a place that holds decision records: a git repository,
groups and projects of a GitLab server, or a folder.
Every source belongs to one space, and the managers of that space add
it, change it and remove it (:doc:`/user/space-sources`).
A *runner* reads the sources and hands their files to Adriano.
Adriano only reads from sources; it never writes to them.

You decide which servers, folders and access tokens the managers may
use.
You do that in the configuration of the runner.

What Adriano reads
------------------

Adriano indexes the Markdown files whose names look like
``2024-01-10-use-postgresql.md``, in the folder that the source names
(``path``) and in every folder below it.
Everything else in a source is ignored.

.. list-table::
   :header-rows: 1

   * - Type
     - Settings
     - A project is
   * - ``git``
     - ``url``, ``ref``, ``path``
     - the repository
   * - ``gitlab``
     - ``url``, ``groups``, ``projects``, ``ref``, ``path``
     - each GitLab project
   * - ``folder``
     - ``folder``, ``path``
     - the folder

``ref`` is the branch or tag to read; without it, the default branch.
A source can also name an access token, and a runner that has to read
it.

The runners read every source again after its interval: five minutes
by default, between one minute and 30 days, chosen by the manager.
A manager can also start a sync at once.

The built-in runner
-------------------

Adriano starts a runner of its own.
It reads only from the servers and folders that its configuration file
lists; without this file it reads nothing.
The file can also hold the names of access tokens that must not be
stored in Adriano:

.. code-block:: toml

   # A server to read from. The runner reads from no others.
   [hosts."gitlab.example.com"]
   spaces = ["*"]

   # A token that managers choose by its name.
   [credentials.gitlab-read]
   token_env = "ADRIANO_GITLAB_TOKEN"
   hosts = ["gitlab.example.com"]
   spaces = ["platform", "payments"]

   # A folder that managers choose by its name.
   [folders.architecture]
   path = "/srv/adr/architecture"
   spaces = ["platform"]

Mount the file, name it in :envvar:`ADRIANO_RUNNER_CONFIG`, and mount
the folders it names read-only.
The container runs as user ID 10001; the files must be readable by
that user.
``spaces`` takes the short names of spaces, or ``"*"`` for all.
The complete format is described in the `documentation of the runner
<https://github.com/exhuma/purveyor/blob/v0.4.0/docs/runner.md>`__.

.. warning::

   The built-in runner runs in the network of Adriano.
   If a server is listed with ``"*"``, every manager of a space can read
   everything on it that needs no access token, and by default everybody
   who is signed in may create a space.
   List only servers that all users may read, or name the spaces.

.. warning::

   Create a space before you name it in the configuration.
   Whoever has a space with this name can use the folder or the token.
   While the runner is registered, only administrators can create a
   space with a name from its configuration.

The built-in runner is a *shared* runner: it reads the sources of
every space, except those whose managers refuse shared runners.

Runners of your own
-------------------

Run a runner elsewhere when a source is not reachable from Adriano, or
when not everybody who manages a space is trusted with the network of
Adriano.
It connects to Adriano; Adriano never connects to it.

#. Create the runner in Adriano and copy its token, which is shown
   once.
   A manager creates a runner of a space on its **Runners** tab, an
   administrator (:envvar:`ADRIANO_OIDC_ADMIN_ROLES`) a shared one on
   the page **Admin**.
#. On the other machine, write a configuration file ``runner.toml`` in
   the same format as above.
   A runner without one reads nothing.
#. In the same folder, start the runner with the command that Adriano
   shows.
   The `documentation of the runner
   <https://github.com/exhuma/purveyor/blob/v0.4.0/docs/runner.md>`__
   describes its settings, and how to run it without Docker.
#. Set :envvar:`ADRIANO_BUILT_IN_RUNNER` to ``false`` if the built-in
   one should not read any more.

A reverse proxy in front of Adriano must let ``/api/runner`` through,
with requests that stay open for up to 30 seconds.
If you do not know everybody who can sign in, limit there how often one
address may call ``/api/runner/claims``.
A runner calls it about twice in a minute, and once more for each source
that it reads.

One source can have 200 MB, and all sources of a space together 600 MB.

Access tokens
-------------

For GitLab, use a token with the scopes ``read_api`` and
``read_repository`` and at least the Reporter role on the projects.
Never grant a write scope.
There are two ways to give it to a source:

In the configuration of the runner
   Managers see its name and never its value.
   ``hosts`` says where it may be sent, ``spaces`` who may use it.
In Adriano
   A manager enters it with the source.
   Adriano stores it encrypted with :envvar:`ADRIANO_ENCRYPTION_KEY`
   and never shows it again.
   A changed key makes it unreadable; the manager enters it again.

When a token expires, the syncs of the source fail and its records
stay as they were.

When something is missing
-------------------------

A source that can't be read never loses records.

.. list-table::
   :header-rows: 1

   * - What happened
     - The records
   * - Server down, token refused, folder not mounted
     - stay
   * - One of several projects can't be read
     - stay; the other projects are updated
   * - A project was archived, left the group or lost the branch
     - go
   * - A file was deleted
     - goes, its approval history stays

When a file moves inside a space, its record and approvals move with
it: Adriano recognises an ADR by its space and ``uuid``.

Removing a source deletes its records, its candidates, its entries on
the Not indexed page and its push tokens.
The approval history stays.
It applies again when the same text comes back to the same space under
the same ``uuid``.

Certificates of your own
------------------------

If a source uses a certificate from an internal certificate authority,
name it in :envvar:`ADRIANO_EXTRA_CA_CERTS`.
The built-in runner uses these certificates too, unless its
configuration has a ``ca_file``.
A runner of your own needs ``ca_file`` in its configuration.
