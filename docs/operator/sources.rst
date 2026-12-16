Connecting sources
==================

A *source registration* tells Adriano where decision records live.
Adriano supports these source types:
``gitlab`` (projects on a GitLab instance) and
``filesystem`` (a folder tree mounted into the container).
The fields every registration shares, including the ``namespace`` it
belongs to, are in :doc:`catalog-file`;
this page covers what is specific to each type.
A registration belongs to exactly one namespace, so a GitLab group
that holds the projects of several namespaces needs one registration
per namespace, each with its own ``scope``.

In every type, Adriano indexes the Markdown files below the
registration's ``path`` whose names look like
``2024-01-10-use-postgresql.md``.
Adriano only reads from sources; it never writes to them.

GitLab
------

.. code-block:: yaml

   - id: gitlab-platform
     namespace: platform
     type: gitlab
     base_url: https://gitlab.example.com
     token_env: ADRIANO_GITLAB_TOKEN_PLATFORM
     scope:
       groups: [platform]
       include_subgroups: true
       projects: [shared/architecture]
     path: doc/decisions
     published_ref: "@project-default"
     intake: [poll, push]
     push_tokens_env: [ADRIANO_PUSH_TOKEN_PLATFORM]

``base_url`` : required
   Address of the GitLab instance.
   Only ``https://`` is accepted, without user name, password, query
   or fragment.
   Use the final address: Adriano does not follow redirects.
``token_env`` : required
   Name of the environment variable that holds the access token
   (see :ref:`catalog-secrets`).
   Adriano reads the variable when a poll opens the source, not when
   it loads the catalog file.
   If the variable is not set or empty, the registration stays enabled
   and push intake keeps working, but every poll of it fails with the
   problem ``token_env_missing``, which names the variable.
   ``adriano check-config --namespace <id>`` lists the variables a
   namespace needs and which of them are set.
``scope`` : required
   Which projects belong to the registration.
   Name at least one group or project; Adriano never indexes
   everything the token can see.

   ``groups``
      Group paths.
      Their projects are included, except archived projects and
      projects only shared with the group.
   ``include_subgroups``
      ``true`` also includes the projects of all sub-groups.
      Default ``false``.
   ``projects``
      Full project paths (``group/sub/project``), included
      individually.

   Upper and lower case do not matter.

   .. warning::

      Prefer ``groups``.
      List individual projects only for a project outside every
      scoped group.
      A listed project that is deleted, or renamed or moved without a
      redirect, is flagged on every poll (``project_not_found``)
      until you fix or remove its entry, and its records stay in the
      catalog until then.
      A renamed project that GitLab still redirects is followed but
      flagged (``project_renamed``) until you update the path.
      Either way only that project is affected; the rest of the
      registration keeps working.
``published_ref`` : required
   The branch whose content counts as published:
   a branch name, or ``"@project-default"`` for each project's own
   default branch.

Access token
~~~~~~~~~~~~

Create a personal, group or project access token with:

- the scope ``read_api`` (nothing else is needed; never grant a
  write scope),
- at least the Reporter role on every project in scope, so it can
  read repository files.

A group access token on the scoped group is usually the simplest
choice.
Mind its expiry date: when the token expires or is revoked, polls of
this registration fail (HTTP 401 or 403 from GitLab) and its records
are marked as possibly out of date until you replace the token and
recreate the container (``docker compose up -d adriano``).

What Adriano does with the projects
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- A project that is archived, leaves a scoped group, or has no
  default branch any more loses its published records at the next
  poll.
- A project whose published branch is missing keeps its records.
- If a listed group cannot be found, or requests keep failing,
  nothing is removed;
  the poll ends as ``partial`` or ``failed``.
- If a project listed under ``scope.projects`` cannot be found or
  read, only that project keeps its records;
  all other projects are updated and cleaned up as usual, and the
  poll ends as ``partial``, naming the project.
  Remove a project you deleted in GitLab from ``scope.projects``
  if you want its records gone.
- When a project is renamed or moved within the scope, its ADRs keep
  their records and approvals:
  Adriano recognises each ADR by its namespace and ``uuid`` and moves
  it to the new path (counted as ``moved`` in the poll summary).
  See :doc:`/developer/decisions/0025-project-problems-stay-local`.
- Temporary GitLab errors and rate limits are retried a few times
  with increasing waits before a request counts as failed.

Filesystem
----------

.. code-block:: yaml

   - id: central
     namespace: platform
     type: filesystem
     root: /srv/adr
     scope:
       projects: [architecture, payments]
     path: doc/decisions
     published_ref: main
     intake: [poll]

``root`` : required
   Folder that holds the projects.
   Each folder directly below it is one project.
   A relative path is resolved against the folder that contains the
   catalog file (``/app`` in the bundled stack); prefer an absolute
   path.
``scope.projects`` : optional
   Index only these project folders.
   Without it, every folder below ``root`` is a project.
``published_ref`` : required
   A free label for the published version, such as ``main``.

Mount the folder read-only into the runner of the registration's
namespace, the only process that reads it, for example in a
``docker-compose.override.yml`` (on Kubernetes, add a volume to that
runner's Deployment):

.. code-block:: yaml

   services:
     runner-platform:
       volumes:
         - /srv/adr:/srv/adr:ro

The container runs as user ID 10001;
the files must be readable by that user.

What to expect:

- If ``root`` is missing or unreadable (for example a volume that
  failed to mount), the poll fails and **nothing is removed**.
- A project folder that disappears from a readable ``root`` loses
  its published records at the next poll.
  So does a project whose ADR folder disappears.
- A file is only read again when its size or modification time
  changes.
- Folder records have no author, so the self-approval check of the
  approval policy cannot apply to them.

TLS for network sources
-----------------------

Adriano verifies the server certificate of every network source,
such as GitLab.
If a source (or the identity provider) uses a certificate from an
internal certificate authority, mount its certificate into the
container and point :envvar:`ADRIANO_EXTRA_CA_CERTS` at it
(see :doc:`deploy/docker-compose` and :doc:`deploy/kubernetes`).
On a test or staging instance only, :envvar:`ADRIANO_TLS_VERIFY`
can turn the checks off instead.
