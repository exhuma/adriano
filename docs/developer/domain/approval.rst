Approval
========

Approval is a formal accept or reject decision by an eligible reviewer
on one exact content revision.
Decisions are stored in the database, never in the Markdown files
(:doc:`/developer/decisions/0007-approval-outside-markdown`).
The rules live in :mod:`app.domain.approval` (pure),
:mod:`app.services.decisions` (the write path) and
:mod:`app.services.approval_view` (the detail page's approval block).

The policy
----------

Approval policies are declared once, in the top-level
``approval_policies`` list of ``catalog.yaml``.
Every namespace names exactly one of them
(``namespaces[].approval_policy``), and several namespaces may share
one.
There is no default policy: each record is decided under the policy of
its own namespace.

.. code-block:: yaml

   approval_policies:
     - id: architecture-board
       version: 1
       required: true
       reviewers:
         users: ["https://idp.example.com|subject-123"]  # issuer|subject
         roles: [adr-reviewer]
       allow_self_approval: false

   namespaces:
     - id: platform
       title: Platform engineering
       approval_policy: architecture-board

``id`` and ``version``
   Recorded with every decision, together with its namespace, so
   history shows which policy applied.

``required``
   ``false`` means approval is not needed in the namespaces that use
   the policy (state ``not_required``).

``reviewers``
   A caller is eligible when their ``issuer|subject`` is listed in
   ``users`` or one of their token roles is listed in ``roles``
   (:py:obj:`app.domain.approval.is_eligible`).
   Eligibility is independent of the grants:
   ``read`` never implies review,
   and being a reviewer grants no ``read`` or ``operate``.
   Deciding needs both: eligibility under the policy of the
   record's namespace, and ``read`` on that namespace.
   A caller without ``read`` sees the record as unknown (404).

``allow_self_approval``
   When ``false``, a reviewer may not decide a record they authored;
   see `Self-approval`_.

A namespace whose policy is missing or invalid does not stop startup.
Every record of that namespace gets the state ``policy_missing``,
the problem is reported by ``check-config``, ``/healthz``
(``policies: problems``) and the UI,
and every decision in it is refused until it is fixed.
It is never treated as "approval not required".

States
------

The state belongs to a record's **current digest**,
evaluated from all decision events of its ADR (namespace and UUID).
:py:obj:`app.domain.approval.evaluate` applies these rules in order:

.. md-mermaid::

   flowchart TD
     start(["record with current digest"])
     d{"draft?"}
     p{"policy of the namespace<br/>configured and valid?"}
     r{"policy required?"}
     e{"decision for this namespace,<br/>UUID and digest?"}
     a{"that decision<br/>is accepted?"}
     o{"any acceptance of<br/>another digest?"}
     pm["policy_missing<br/>needs approval"]
     nr["not_required<br/>no approval needed"]
     ac["accepted<br/>no approval needed"]
     rj["rejected<br/>needs approval"]
     cs["changed_since_acceptance<br/>needs approval"]
     pe["pending<br/>needs approval"]
     dr["draft<br/>no approval needed"]

     start --> d
     d -- "yes" --> dr
     d -- "no" --> p
     p -- "no" --> pm
     p -- "yes" --> r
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
mirrors the same rules in SQL, with the policy of each namespace
(a ``CASE`` on the row's namespace), so the filter paginates correctly;
``tests/storage/test_approval_parity.py`` keeps the two in step.

A draft is content whose header says ``draft: true``
(:doc:`/developer/decisions/0026-draft-flag`).
The flag is read when the content is stored (``record.draft``),
so the SQL rule is a ``CASE`` on that column.
It wins over every other rule, also over a missing policy:
nobody can decide a draft, so it never needs approval.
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
For a published row that is the latest successfully polled content,
so the UI shows its freshness next to the state
(see `Freshness`_).

Acceptance before publication
   A reviewer may accept a candidate while it is still on a feature
   branch; the UI shows "Accepted — candidate" with its ref.
   An accepted candidate is authoritative for implementation.

Promotion
   Decisions are keyed by namespace, UUID and digest, not by row.
   When a poll later finds the same digest on the published ref,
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
   A namespace and UUID are one ADR wherever its file lives.
   When the file moves to another path, project or registration of the
   namespace, the
   published row keeps its decisions, so the state does not change
   (:doc:`records`).

Recording a decision
--------------------

``POST /api/v1/ns/{namespace}/records/{uuid}/decisions`` with
``{action, comment?, expected_digest?}``
(``comment`` up to 2,000 characters).
:py:obj:`app.services.decisions.decision_blocker` checks, in order,
and the same function gives the detail page its ``can_decide`` flag
and reason:

1. the record exists and the caller can read its namespace, else 404
   ``record_not_found``, with the same answer for an unknown
   namespace
   (the optional ``ref`` query parameter picks a candidate; without it
   the published row is decided, or the newest candidate when there is
   no published row);
2. the record is not a draft, else 409 ``draft``;
3. the namespace's policy is configured, else 409 ``policy_missing``;
4. that policy requires approval, else 409 ``approval_not_required``;
5. the caller is eligible under it, else 403 ``not_eligible``;
6. the record is approvable, else 409 ``not_approvable``;
7. it is not a self-approval, else 403 ``self_approval``;
8. ``expected_digest``, when sent, equals the current digest,
   else 409 ``digest_changed`` (a reviewer never decides content they
   did not see);
9. no decision exists yet for this namespace, UUID and digest,
   else 409 ``already_decided``.

The event is appended with ``ON CONFLICT DO NOTHING`` against
``uq_decision_event_ns_uuid_digest``, so two concurrent decisions on
one digest produce exactly one event and one 409.
The server sets the event id and ``created_at``;
the event also stores the actor's ``issuer``, ``subject``,
display name and email, the namespace, the policy id and version,
and provenance (kind, source, project, ref, path and source URL at
decision time).

One decision per digest means a rejection is final for that content.
Changed content has a new digest and a fresh ``pending`` or
``changed_since_acceptance`` state.

Self-approval
-------------

With ``allow_self_approval: false``, a decision is refused when the
record's ``author`` equals the reviewer's verified email
(case-insensitive) or the reviewer's ``issuer|subject``.

``author`` is known only for candidates whose CI push supplied it.
Neither source adapter provides one:
the filesystem has no such concept,
and the GitLab adapter does not fetch per-file commit authors
(it would cost one slow request per changed file).
The check therefore cannot block self-approval of polled records.
This is a documented limit of the policy, not a security guarantee.

Diffs
-----

``GET /api/v1/ns/{namespace}/records/{uuid}/diff``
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

A registration is stale when it has never polled successfully,
its last poll failed or was partial,
or its last successful poll is older than
``ADRIANO_STALE_AFTER_MINUTES`` (default 120)
(:py:obj:`app.services.sources_view.is_stale`).
The UI then shows a banner next to a published record's state and never
claims that the indexed revision is the current published content.
The approval state itself is still evaluated normally against what was
last indexed.

Errata
------

An erratum is approved exactly like a decision, on its own namespace,
UUID and digest, under its namespace's policy;
the corrected decision is never touched.
The UI words the states as a report:

* ``pending`` and ``policy_missing``: Reported
* ``accepted``: Verified
* ``rejected``: Rejected
* ``changed_since_acceptance``: Changed since verification
* ``not_required``: Published (no review required)

See :doc:`errata` for how errata are counted on a decision.
