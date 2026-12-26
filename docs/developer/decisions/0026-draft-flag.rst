0026: A draft flag holds back decisions and links
=================================================

:Status: Accepted; amends :doc:`0014-derived-display-status` and
   :doc:`0019-approval-state-derived-on-read`.
:Date: 2026-12-12

Context
-------

Authors push an ADR long before it is ready for review,
for example from a branch while the text is still changing.
Until now such content was listed as needing approval,
and a reviewer could accept text the author had not finished.
Its links took effect at once:
a half-written replacement with ``obsoletes`` marked the decision it
replaces as obsolete.

Authors need a way to say "not ready yet" that lives in the document
itself and that the catalog respects.

Decision
--------

* An author marks an ADR as a draft with ``draft: true`` in its
  header.
  This applies to decisions and errata, published and candidate rows
  alike.
* Only a YAML boolean is accepted.
  Any other value is an error, and the record is treated as a draft:
  a mistyped flag fails closed.
* The header is part of the content digest,
  so removing the flag gives new content that needs its own decision.
* ``draft`` is an approval state that comes before every other rule,
  in :py:obj:`app.domain.approval.evaluate` and in
  :py:obj:`app.storage.postgres.approval_sql.approval_join` alike.
  A draft does not need approval, so it is not in "Needs approval".
* Nobody can accept or reject a draft.
  The decision endpoint answers 409 ``draft`` right after it found the
  record, before every other check.
* A draft's links are dormant.
  Its ``updates`` and ``obsoletes`` are listed on both ends, marked as
  a draft, but they do not change the target's display status.
  This amends :doc:`0014-derived-display-status`:
  the status is derived from the links that take effect.
* Draft errata have their own count in the errata summary and are in
  neither the published total nor the proposed count.
* Search lists drafts by default; ``draft=true`` keeps only drafts and
  ``draft=false`` leaves them out.
* The flag is stored in ``record.draft`` when the content is read.
  This amends :doc:`0019-approval-state-derived-on-read`:
  rule 0 reads that column in SQL and the parsed flag in Python.

Rejected alternatives:

* A separate ``status: draft`` field.
  :doc:`0014-derived-display-status` keeps authored status out of the
  header, and a boolean says exactly one thing.
* Treating every candidate as a draft.
  Candidates are how reviewers see a change before it is merged,
  so they must stay decidable.

Consequences
------------

* Authors can push work in progress early.
  Reviewers see it labelled "Draft", not "Pending approval",
  and cannot decide it by mistake.
* Once the flag is removed, the content gets the usual states:
  pending, or changed since acceptance when an earlier version was
  accepted.
* Turning accepted content back into a draft changes its digest,
  so it shows "Draft".
  The acceptance stays in the history and applies again if exactly the
  accepted content comes back.
* The divergence notice still compares digests:
  a published draft of an ADR whose other content was accepted is
  reported as published content that is not accepted.
* The parity test covers the draft state under every policy variant,
  so the SQL and Python rules cannot drift apart.
