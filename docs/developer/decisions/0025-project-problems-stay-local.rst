0025: A problem with one listed project stays local to it
=========================================================

:Status: Superseded by :doc:`0031-spaces-in-the-database`:
   the rule stays, and the runners follow it.
:Date: 2026-11-30

Context
-------

A GitLab registration can name individual projects in
``scope.projects``.
Issue #7 showed two weaknesses of that:

* A listed project that GitLab could not read made the whole project
  listing incomplete.
  No deletion was then reconciled for *any* project of the
  registration, so a single deleted project froze clean-up for all
  the others.
* GitLab answers a renamed project's old path with the project under
  its new path.
  The new path failed the scope check, the project dropped out of a
  complete listing, and its records were deleted.

Decision
--------

* A problem with one explicitly listed project is a *project issue*
  (``project_not_found``, ``project_unavailable``,
  ``project_renamed``).
  It affects only that project: its records are kept, the poll is
  ``partial`` and names the project, and every other project is
  reconciled normally.
  Only a failed group listing still makes the whole listing
  incomplete, because then nobody knows which projects are missing.
* A renamed explicit project keeps being polled under its new path and
  is flagged until ``catalog.yaml`` is updated.
* Following a rename needs no mechanism of its own.
  The ADR UUID is the record's identity
  (:doc:`0023-uuid-is-the-only-identity`), so a file that reappears
  under the new path is a move: the row keeps its first-seen time and
  its approvals.
* Groups remain the recommended scope.
  Individual projects are supported, and the operator documentation
  warns about them.

Consequences
------------

* A deleted explicit project keeps its records until an operator
  removes it from ``catalog.yaml``.
  The Sources page shows ``project_not_found`` until then.
* Approvals survive a rename, also when the new project is covered by
  another registration polled in the same run.
* If the renamed project cannot be read in the poll that notices the
  rename, its old rows are removed and the next poll creates them
  again under the new path.
  Their approvals still apply (they are keyed by UUID and digest);
  only the first-seen time starts again.
* Push intake checks the configured scope, so CI pushes from a renamed
  explicit project are refused until the configuration is updated.
