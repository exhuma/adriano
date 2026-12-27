Approval
========

Approval is a formal accept or reject decision by an eligible reviewer
on one exact content revision.
Decisions are stored in the database, never in the Markdown files
(:doc:`/developer/decisions/0007-approval-outside-markdown`).
The rules live in :mod:`app.domain.approval` (pure),
:mod:`app.services.decisions` (the write path) and
:mod:`app.services.approval_view` (the detail page's approval block).

The settings of a space
-----------------------

The managers of a space decide two things
(:class:`app.domain.approval.Policy`):

``approval_required`` (default ``true``)
   ``false`` means approval is not needed in this space
   (state ``not_required``).

``allow_self_approval`` (default ``false``)
   When ``false``, a reviewer may not decide a record they authored;
   see `Self-approval`_.

Whoever holds the permission ``review`` in the space may decide there.
``review`` includes ``read``; neither ``read`` nor ``manage`` includes
``review``.
A caller who can't read the space sees the record as unknown (404).

States
------

The state belongs to a record's **current digest**,
evaluated from all decision events of its ADR (space and UUID).
:py:obj:`app.domain.approval.evaluate` applies these rules in order:

.. md-mermaid::

   flowchart TD
     start(["record with current digest"])
     d{"draft?"}
     r{"approval required<br/>in the space?"}
     e{"decision for this space,<br/>UUID and digest?"}
     a{"that decision<br/>is accepted?"}
     o{"any acceptance of<br/>another digest?"}
     nr["not_required<br/>no approval needed"]
     ac["accepted<br/>no approval needed"]
     rj["rejected<br/>needs approval"]
     cs["changed_since_acceptance<br/>needs approval"]
     pe["pending<br/>needs approval"]
     dr["draft<br/>no approval needed"]

     start --> d
     d -- "yes" --> dr
     d -- "no" --> r
     r -- "no" --> nr
     r -- "yes" --> e
     e -- "yes" --> a
     a -- "yes" --> ac
     a -- "no" --> rj
     e -- "no" --> o
     o -- "yes" --> cs
     o -- "no" --> pe

The "Needs approval" filter returns every state except ``draft``,
``accepted`` and ``not_required``.
:py:obj:`app.storage.postgres.approval_sql.approval_join`
mirrors the same rules in SQL, with the settings of each space
(a ``CASE`` on the row's space), so the filter paginates correctly;
``tests/storage/test_approval_parity.py`` keeps the two in step.

A draft is content whose header says ``draft: true``
(:doc:`/developer/decisions/0026-draft-flag`).
The flag is read when the content is stored (``record.draft``),
so the SQL rule is a ``CASE`` on that column.
It wins over every other rule: nobody can decide a draft, so it never needs approval.
Removing the flag changes the digest,
and the content without it is evaluated by the usual rules.

``approvable`` does not change the state.
A record with bad encoding shows ``pending``
(or ``changed_since_acceptance``) with a reason and cannot be decided;
the UI labels it "Blocked".
A document without a valid UUID is not a record and has no state.

Candidates, published rows and promotion
----------------------------------------

Approval always evaluates a stored revision, never a live source read.
For a published row that is the content of the latest sync,
so the UI shows its freshness next to the state
(see `Freshness`_).

Acceptance before publication
   A reviewer may accept a candidate while it is still on a feature
   branch; the UI shows "Accepted — candidate" with its ref.
   An accepted candidate is authoritative for implementation.

Promotion
   Decisions are keyed by space, UUID and digest, not by row.
   When a sync later finds the same digest on the published branch,
   the published row is ``accepted`` ("Accepted — published") with the
   full history.
   Nothing is copied or re-decided.

Divergence
   If the published digest differs from an accepted candidate's,
   both rows stay.
   The published row shows ``changed_since_acceptance``
   and a divergence notice linking to the accepted revision;
   a candidate whose published sibling differs links to it too.
   Acceptance never moves across digests.

Competing candidates
   Several candidates of one ADR on different refs are separate
   rows with independent states.
   The detail page lists the others with their states;
   deciding one never affects another digest.

Moves
   A space and UUID are one ADR wherever its file lives.
   When the file moves to another path, project or source of the
   space, the published row keeps its decisions, so the state does not change
   (:doc:`records`).

Recording a decision
--------------------

``POST /api/v1/spaces/{space}/records/{uuid}/decisions`` with
``{action, comment?, expected_digest?}``
(``comment`` up to 2,000 characters).
:py:obj:`app.services.decisions.decision_blocker` checks, in order,
and the same function gives the detail page its ``can_decide`` flag
and reason:

1. the record exists and the caller can read its space, else 404
   ``record_not_found``, with the same answer for an unknown
   space
   (the optional ``ref`` query parameter picks a candidate; without it
   the published row is decided, or the newest candidate when there is
   no published row);
2. the record is not a draft, else 409 ``draft``;
3. the space requires approval, else 409 ``approval_not_required``;
4. the caller may review there, else 403 ``not_eligible``;
5. the record is approvable, else 409 ``not_approvable``;
6. it is not a self-approval, else 403 ``self_approval``;
7. ``expected_digest``, when sent, equals the current digest,
   else 409 ``digest_changed`` (a reviewer never decides content they
   did not see);
8. no decision exists yet for this space, UUID and digest,
   else 409 ``already_decided``.

The event is appended with ``ON CONFLICT DO NOTHING`` against
``uq_decision_event_space_uuid_digest``, so two concurrent decisions on
one digest produce exactly one event and one 409.
The server sets the event id and ``created_at``;
the event also stores the actor's id, display name and email, the
space, and provenance (kind, source, project, ref, path and source URL at
decision time).

One decision per digest means a rejection is final for that content.
Changed content has a new digest and a fresh ``pending`` or
``changed_since_acceptance`` state.

Self-approval
-------------

With ``allow_self_approval: false``, a decision is refused when the
record's ``author`` equals the reviewer's verified email
(case-insensitive).

``author`` is known only for candidates whose CI push supplied it.
The runners deliver no author.
The check therefore cannot block self-approval of records read from a
source.
This is a documented limit, not a security guarantee.

Diffs
-----

``GET /api/v1/spaces/{space}/records/{uuid}/diff``
(:mod:`app.services.diff`) is a unified
diff between two stored revisions, labelled with both digests.
The default base is the identity's last decided revision other than the
current one (latest acceptance, else latest rejection,
:py:obj:`app.domain.approval.last_decided`),
else the row's ``previous_digest``,
else there is no prior revision.
Only digests related to the record can be requested;
any other digest answers 404 ``unknown_revision``,
so the endpoint cannot read arbitrary snapshots.

Freshness
---------

A source is stale when it was never synced successfully, when its last
sync failed, or when the last success is older than two intervals and
five minutes (:py:obj:`app.services.sources_view.is_stale`).
The UI then shows a banner next to a published record's state and never
claims that the indexed revision is the current published content.
The approval state itself is still evaluated normally against what was
last indexed.

Errata
------

An erratum is approved exactly like a decision, on its own space,
UUID and digest;
the corrected decision is never touched.
The UI words the states as a report:

* ``pending``: Reported
* ``accepted``: Verified
* ``rejected``: Rejected
* ``changed_since_acceptance``: Changed since verification
* ``not_required``: Published (no review required)

See :doc:`errata` for how errata are counted on a decision.
