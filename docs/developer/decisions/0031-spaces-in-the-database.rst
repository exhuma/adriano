0031: Spaces and sources in the database, read by runners
=========================================================

:Status: Accepted; supersedes :doc:`0009-single-config-file`,
   :doc:`0016-filesystem-source`,
   :doc:`0025-project-problems-stay-local`, :doc:`0027-namespaces` and
   :doc:`0029-ingest-runner-per-namespace`, and amends
   :doc:`0004-reads-from-local-index`,
   :doc:`0005-separate-poll-and-push`, :doc:`0012-push-tokens`,
   :doc:`0021-extra-ca-certificates`, :doc:`0024-not-indexed-list` and
   :doc:`0028-public-namespaces`.
   Amended by :doc:`0032-spaces-decide-for-themselves`.
:Date: 2026-12-27

Context
-------

One file, ``catalog.yaml``, held every namespace with its sources,
roles and approval policy (:doc:`0009-single-config-file`).
Only the operator could change it, and each change needed a restart.
A team that wanted a namespace, a source or another reviewer had to ask
the operator.

Each namespace needed a runner process of its own
(:doc:`0029-ingest-runner-per-namespace`), so even a small deployment
had several containers.

Other applications need the same: spaces with members, and files from
git repositories, GitLab and folders.
The code for this was the largest part of Adriano and had little to do
with decisions.

Decision
--------

#. **The library** ``purveyor`` **manages spaces, members, sources and
   runners.**
   Adriano keeps what is about decisions: records, approval, candidates
   and the settings of a space that concern them.
#. **A namespace is called a space**, a registration a source, and a
   poll a sync.
   The short name of a space is what the namespace id was: it is part
   of the identity of an ADR and of the links between ADRs.
#. **People manage spaces in Adriano.**
   Everybody who is signed in may create one, unless a setting limits
   it.
   The catalog file and everything around it are gone.
#. **Three permissions**: ``read``, ``review`` and ``manage``.
   ``review`` and ``manage`` include ``read``; who manages does not
   review because of that.
   ``operate`` is gone.
   The approval policies are gone, too: the permission says who
   reviews, and two switches of the space say whether approval is
   required and whether authors may approve their own work.
#. **An administrator of the instance reads nothing.**
   They manage the shared runners and appoint a manager for a space
   that lost its last one.
#. **Runners deliver files, Adriano interprets them.**
   A runner reads a source and sends the files over HTTP.
   Adriano compares them with its records in the transaction that makes
   the files the present ones.
   The web process starts a runner by default; others can run anywhere
   and need no access to the database.
#. **Decisions outlive their source.**
   Removing a source deletes its records, but not the decisions about
   them.
   A space with decisions can't be deleted.
   Foreign keys enforce both.
#. **Push tokens are created in Adriano**, for one source each, and
   stored as hashes.
   The token names the source, so the push does not.

Alternatives considered
-----------------------

Keep the file and add a user interface for it
   Two places to change the same thing, or a program that rewrites a
   file an operator maintains.

Import the old file and the old database
   Adriano was not in productive use, so nobody would have needed it.
   The upgrade guide describes the few steps by hand.

Keep a runner per space
   Better isolation, and the reason for
   :doc:`0029-ingest-runner-per-namespace`.
   It stays possible, but it is the wrong default for a small
   deployment.

Let the runners parse the files
   Less traffic, but every runner would have to be updated together
   with Adriano.

Consequences
------------

- A team sets up its own space without an operator and without a
  restart.
- The smallest deployment is one container and a database.
- A manager decides from where the built-in runner reads.
  Whoever doesn't trust every manager with the network of Adriano lists
  the allowed hosts, or runs a runner elsewhere
  (:doc:`/operator/sources`).
- The files of every source are stored in the database, in addition to
  the revisions.
- Spaces are no longer described in a file that can be reviewed and
  versioned.
  The API can do the same: ``scripts/demo_setup.py`` is an example.
- A new database is needed; the decisions of the old one are not
  carried over (:doc:`/operator/upgrades`).
