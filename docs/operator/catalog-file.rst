The catalog file
================

The catalog file (``catalog.yaml``) says four things:

- which **namespaces** exist and which approval policy decides each
  (``namespaces``),
- which **sources** Adriano indexes, each in one namespace
  (``sources``),
- who may **approve** decisions (``approval_policies``),
- what each identity-provider **role** may do in which namespace
  (``access``).

It is read once, when a container starts: the web and every ingest
runner (:doc:`polling`) each read it for themselves.
After editing it, validate it, then restart the web and the runners
(``docker compose restart adriano runner-platform``, or
``kubectl rollout restart deployment/adriano`` and the same for each
runner after updating the ConfigMap).

A complete example
------------------

The two sources below are examples of the two source types.
A deployment may use only one type, for example folders only.

.. code-block:: yaml

   approval_policies:
     - id: architecture-board
       version: 1
       required: true
       reviewers:
         users: ["https://idp.example.com/realms/adr|3f1c0d2e-subject"]
         roles: [adr-reviewer]
       allow_self_approval: false

   access:
     read: [adr-admin]
     operate: [adr-admin]

   namespaces:
     - id: platform
       title: Platform engineering
       approval_policy: architecture-board
       access:
         read: [adr-reader, adr-reviewer]
         public: true
     - id: payments
       title: Payments
       approval_policy: architecture-board
       access:
         read: [payments-team, adr-reviewer]
         operate: [payments-team]

   sources:
     - id: gitlab-platform
       namespace: platform
       type: gitlab
       base_url: https://gitlab.example.com
       token_env: ADRIANO_GITLAB_TOKEN_PLATFORM
       scope:
         groups: [platform]
         include_subgroups: true
       path: doc/decisions
       published_ref: "@project-default"
       intake: [poll, push]
       push_tokens_env: [ADRIANO_PUSH_TOKEN_PLATFORM]

     - id: central
       namespace: payments
       type: filesystem
       root: /srv/adr
       scope:
         projects: [ledger]
       path: doc/decisions
       published_ref: main
       intake: [poll]

Validating the file
-------------------

Run the check after every change, before restarting:

.. code-block:: sh

   docker compose run --rm --no-deps adriano adriano check-config

It needs no database.
It prints every namespace with its approval policy and grants, the
approval policies, every registration with its namespace and state,
the sign-in mode and every problem found,
then exits with 0 when there is no error (warnings are allowed)
and 1 otherwise.
See :doc:`cli` for the full output.

A problem in the file never stops Adriano.
Instead:

- An invalid source entry disables only that source.
  The reason is shown by ``check-config``, in the start-up log and
  on the Sources page.
- A namespace whose approval policy is missing or invalid still
  exists, but its records show ``policy_missing`` and every approval
  decision in it is refused until it is fixed (``/healthz`` reports
  ``policies: problems``).
- A missing or invalid ``access`` block grants nothing.
  A namespace that no role can read is visible to nobody, unless it
  is public (see :ref:`catalog-public`).
- A source entry without a known ``namespace`` is reported and
  skipped.
- With no ``namespaces`` at all, no source can be registered.
- Unknown top-level sections are ignored, with a warning.

Sources
-------

``sources`` is a list.
Each entry is one *registration*: one place Adriano indexes records
from.
The common fields are below; the type-specific fields are in
:doc:`sources`.

``id`` : required
   Stable name of the registration: letters, digits, ``.``, ``_`` and
   ``-``, up to 64 characters, starting with a letter or digit.
   It appears in the UI, in CI pushes and in the approval history.
   **Do not rename it**: a renamed registration is a new source,
   and the records and approvals of the old name stay attached to
   the old one.
``namespace`` : required
   The ``id`` of one of the ``namespaces`` (see below).
   A missing or unknown namespace is an error and the entry is
   skipped.
   A GitLab group that holds the projects of several namespaces needs
   one registration per namespace, each with its own project
   ``scope``.
``type`` : required
   ``gitlab`` or ``filesystem``.
``path`` : optional, default ``doc/decisions``
   Folder that holds the decision records inside each project.
   It may not leave the project (no ``..``).
   Files below it (also in sub-folders) are indexed when their name
   looks like ``2024-01-10-use-postgresql.md``.
``published_ref`` : required
   Which version counts as *published*.
   For GitLab, a branch name, or ``"@project-default"`` for each
   project's own default branch.
   For a folder, a free label such as ``main``.
   CI may not push candidates for this ref.
``scope`` : optional for folders, required for GitLab
   Which projects belong to this registration (see :doc:`sources`).
``intake`` : optional, default ``[poll]``
   ``poll`` indexes the source on a schedule and on request, by the
   runner of its namespace;
   ``push`` lets CI push candidates for it.
   Use ``[poll, push]`` for both.
``push_tokens_env`` : optional
   Names of the environment variables that hold this registration's
   CI push tokens (:doc:`ci-push`).
   Several names allow rotating tokens one at a time.

Order matters
~~~~~~~~~~~~~

An ADR is identified by its namespace and its ``uuid``, across all
registrations and projects of the namespace, so the order of
registrations never hides a file.
If two files of one namespace carry the same UUID, the one already
indexed keeps it and the other appears in the
:doc:`not-indexed list <not-indexed>`.
When both are new in one poll, the registration listed **first**
wins, then the project, then the path.
The same UUID in two namespaces is two ADRs; nothing compares them.
A file that moves to another folder, project or registration of its
namespace keeps its record and its approvals.

Keeping the namespace
~~~~~~~~~~~~~~~~~~~~~

A registration keeps the namespace it was first stored with.
If the file gives a stored registration another namespace, Adriano
keeps the stored one and disables the registration with the
configuration error ``namespace_changed``
("its namespace changed in catalog.yaml; give the registration a new
id to move it").
The error names neither namespace, since the operators of the stored
namespace see it and may not see the other one; the log names both
("namespace changed from A to B").
Its records stay where they are.
To move a project to another namespace, register it under a new
``id``; it then creates new ADRs in the new namespace, and the
approvals stay with the old ones.

Removing a registration
~~~~~~~~~~~~~~~~~~~~~~~

A registration you delete from the file is disabled when the web or
the runner of its namespace next starts, never deleted.
Its records stay browsable, and its approval history is kept.

Removing a namespace
~~~~~~~~~~~~~~~~~~~~

A namespace you delete from the file keeps its registrations,
records and history in the database, hidden from every user
(nothing is visible without a grant), and has no runner:
``adriano runner --namespace <id>`` exits with ``2``.
Nothing clears its entries or its records.
Add the namespace to the file again to bring it back as it was.

Namespaces
----------

``namespaces`` is a list.
A namespace groups registrations, and decides who may read them and
under which approval policy their ADRs are decided.
At least one is required.

``id`` : required
   Lower-case letters, digits and ``-``, starting with a letter or
   digit, up to 63 characters.
   It appears in addresses (``/ns/<id>/records/...``) and in links
   between ADRs (``<id>:<uuid>``).
   A duplicate id is an error and the later entry is ignored.
``title`` : required
   The name shown in the UI.
``approval_policy`` : required
   The ``id`` of one entry of ``approval_policies``.
   There is no default policy.
   A missing or unknown reference is an error; the namespace shows
   every record as ``policy_missing`` and refuses decisions until it
   is fixed.
``access`` : optional
   The roles that may ``read`` and ``operate`` this namespace, and
   whether it is public (see :ref:`catalog-access` and
   :ref:`catalog-public`).

Approval policies
-----------------

``approval_policies`` is a list; each entry is declared once and any
number of namespaces may name it.
A policy that no namespace uses is reported as a warning.
How reviewers use it is described in the :doc:`user guide
</user/index>`.

``id`` : required
   Name of the policy, unique in the list.
   It is recorded with every decision.
``version`` : required, a whole number of at least 1
   Recorded with every decision.
   Raise it when you change who may approve, so the history shows
   which rules applied.
``required`` : optional, default ``true``
   ``false`` means no record of the namespaces that use the policy
   needs approval at all; every record shows as not requiring review.
``reviewers.users`` : optional
   Individual reviewers, each written as ``issuer|subject``:
   the issuer of their tokens and their user ID at the identity
   provider, separated by ``|``.
   An email address or display name does not work.
``reviewers.roles`` : optional
   Role names (from the roles claim) whose holders may review.
``allow_self_approval`` : optional, default ``false``
   With ``false``, a reviewer cannot decide a record whose recorded
   author has the reviewer's email address.
   Only CI pushes that send an ``author`` record one
   (:doc:`ci-push`); polled records have no author,
   so this check cannot stop self-approval for them.

With ``required: true`` and no reviewers at all, nobody can decide;
``check-config`` warns about it.

.. note::

   Being a reviewer does not grant ``read``.
   A reviewer decides a record only in a namespace they can read.
   Give the reviewer roles ``read`` on every namespace that uses the
   policy; ``check-config`` warns about a reviewer role that cannot
   read such a namespace.
   It cannot check individual ``reviewers.users``, whose roles are
   known only at sign-in.

.. _catalog-access:

Access
------

Grants name IdP roles, exactly as they appear in the roles claim of
the access token (:envvar:`ADRIANO_OIDC_ROLES_CLAIM`), and are
given per permission:

``read``
   Browse and search the namespace's records, candidates, decisions
   and Not indexed entries, and see its sources.
``operate``
   Start polls of the namespace's registrations ("Poll now" on the
   Sources page) and see the problem details and recovery hints of
   those registrations.

The ``access`` block at the top level grants on **every** namespace
(for administrators).
The ``access`` block of a namespace grants on that namespace only,
in addition to the top-level one.

.. code-block:: yaml

   access:
     read: [adr-admin]
     operate: [adr-admin]

Permissions do not include each other: ``operate`` does not imply
``read``, so give operators both.
Deny by default: a role that is not listed grants nothing, and a
missing or invalid block grants nothing.
Reviewing is not a permission; it comes from the ``reviewers`` of the
namespace's approval policy, and deciding needs ``read`` as well.

.. _catalog-public:

Public namespaces
~~~~~~~~~~~~~~~~~

``public: true`` in a namespace's own ``access`` block makes the
namespace public:

.. code-block:: yaml

   namespaces:
     - id: platform
       title: Platform engineering
       approval_policy: architecture-board
       access:
         read: [adr-reviewer]
         public: true

Everybody who cannot read the namespace sees its *published* records:
signed-out visitors and signed-in users without a grant alike.
A public namespace shows:

- its published ADRs and published errata, and the links between
  them;
- the outcome of each approval (accepted or rejected, and when);
- the title and id of the namespace, in the namespace filter.

It never shows to anyone without ``read``:

- candidates, the Not indexed list, and the registrations with their
  errors;
- who decided a record and the comment they gave;
- the comparison of two revisions (signed-out visitors are asked to
  sign in; signed-in users without ``read`` are refused);
- the sync state of the sources behind a record, and where on the
  server or on which host a record's file lives.

Deciding needs ``read``.
A public namespace that no role can read therefore has nobody who can
review; ``check-config`` warns that it has no reader and says that
only its published records are visible, to everyone.

``public`` is valid only in a namespace's own ``access`` block.
In the top-level ``access`` block it is an error, and it is ignored:
one line there would otherwise open every namespace, including those
added later.
``check-config`` prints ``public=true`` or ``public=false`` for each
namespace.
Without a public namespace, signed-out visitors see the sign-in page
only.

.. _catalog-signed-in:

Every signed-in user
~~~~~~~~~~~~~~~~~~~~

The pseudo-role ``adriano:signed-in`` in a ``read`` or ``operate``
list grants that permission to every signed-in user, whatever roles
their identity provider gives them:

.. code-block:: yaml

   access:
     read: [adr-admin, "adriano:signed-in"]

It never matches a signed-out visitor.
Use it in ``read`` to open a namespace to everyone in the company.
``check-config`` warns when it appears in ``operate``, since every
signed-in user could then start polls and see the sources' error
details.
Adriano cannot tell an identity-provider role literally named
``adriano:signed-in`` from the pseudo-role, so do not create one.
