Writing decisions and errata
============================

This page is for authors.
It describes the file you write so that Adriano can read it.
A decision is one Markdown file with a short header on top.

How a file reaches the catalog
------------------------------

You do not upload anything.
There are two ways your file gets in:

Published decisions
   Publish the file where your team's source reads from, for
   example the published branch of the Git project or the shared
   folder.
   The catalog reads its sources regularly and picks the file up on
   the next read.

Proposals (candidates)
   Your team's pipeline can send a file from any ref, for example a
   branch.
   It then appears as a **Candidate** with its ref, so
   reviewers can accept it before it is published.

Whichever way it arrives, the catalog never changes your file.
A file the catalog cannot index, for example because it has no valid
``uuid``, is not lost: it is listed on the **Not indexed** page with
the reason; see :doc:`not-indexed`.
To change a decision, edit the file and let it be collected again.
Reviewers then see "Changed since acceptance" if it was accepted
before.

:doc:`space-sources` and :doc:`push-tokens` describe how the managers of
a space set this up.

Where to put the file
---------------------

Save the file in the folder that your team's source reads
(subfolders are fine), usually ``doc/decisions/``.
The managers of your space know which one it is.
The name must start with the date, then a short description:

.. code-block:: text

   doc/decisions/2025-02-20-add-rest-gateway.md

A file whose name does not follow this pattern is ignored.
That is useful for a ``README.md`` that lives next to your
decisions.

The header
----------

The header sits between two lines of three dashes at the very top of
the file.
It is written in YAML.

uuid : required
   A unique identifier for the decision, such as
   ``0b0c2f4e-1a2b-4c3d-8e9f-001122334455``.
   Create it once and never change it.
   It is the decision's identity: every link, address and approval
   uses it.
   It must be unique in its space, across all projects and
   sources of it.
   The same ``uuid`` in another space is another decision.
   Because the catalog follows the identifier, you can rename the
   file or move it to another folder, project or source of the same
   space, and the decision keeps its address, history and
   approvals.
   A file belongs to the space of the source it is read from.
   Moving it to a source of another space makes a new decision
   there; its approvals stay with the old one.
   When you copy a file to start a new decision, create a new
   ``uuid`` for the copy.
   Without a valid ``uuid`` the file is not indexed.
   If another file of the same space already uses the same
   ``uuid``, the file that was indexed first keeps it and the other is
   not indexed.

title : optional
   The name shown in the catalog.
   If you leave it out, the first level-one heading of the text is
   used, and otherwise the file name.

decision-date : optional
   The day the decision was made, written ``YYYY-MM-DD``.
   If you leave it out, the catalog shows a warning.
   A date in the file name is shown too, labelled as inferred, but
   it is never used as the decision date.

updates : optional
   A list of identifiers of earlier decisions that this one changes.
   Write it on the **newer** decision.

obsoletes : optional
   A list of identifiers of earlier decisions that this one
   replaces entirely.
   Write it on the **newer** decision.
   The older decision then shows "This decision is obsolete".

An identifier in ``updates`` and ``obsoletes`` is a bare ``uuid``,
which targets a decision in the **same space** as this one.
To link to a decision in another space, write
``<space>:<uuid>``, the short name of the space, a colon and the
``uuid``:

.. code-block:: yaml

   updates: [platform:113c10a5-faad-4877-bd44-9f9ff69dc2eb]

The link shows on both decisions, but does not change the status of the
one in the other space: its own team decides about that
(:ref:`other-team-replaces-ours`).
Readers who cannot read the other space see a placeholder that
names it, and nothing else, in place of the link.
A short name with a typo shows the same placeholder;
only readers of every space see a warning that the space is
unknown, so check the name when you write the link.

draft : optional
   ``true`` while you are still writing the decision.
   Nobody can accept or reject a draft, and its ``updates`` and
   ``obsoletes`` have no effect yet; see `Drafts`_.

Fields that Adriano does not know produce a warning, which usually
points to a typo.

Everything after the header is the decision text.
Write it as ordinary Markdown.
A common outline is *Context*, *Decision* and *Consequences*.

Complete example
----------------

.. code-block:: markdown

   ---
   title: Add a REST gateway in front of gRPC services
   uuid: 1790fef2-54d8-4191-84a1-3b7104c4940c
   decision-date: 2025-02-20
   obsoletes: [70cba06c-46f1-4000-a088-0fe467a12a2c]
   ---
   # Add a REST gateway in front of gRPC services

   ## Context

   External partners occasionally need to call internal services
   that moved to gRPC-only, but cannot adopt a gRPC client.

   ## Decision

   Internal services exposed to partners run a generated REST/JSON
   gateway alongside their gRPC listener.

   ## Consequences

   Services that need external exposure carry a small amount of
   extra generated code.

Drafts
------

To push a decision before it is finished, add ``draft: true`` to its
header:

.. code-block:: markdown

   ---
   title: Add a REST gateway in front of gRPC services
   uuid: 1790fef2-54d8-4191-84a1-3b7104c4940c
   draft: true
   obsoletes: [70cba06c-46f1-4000-a088-0fe467a12a2c]
   ---

While the flag is there:

* The decision is labelled **Draft** everywhere.
  Reviewers can read it but cannot accept or reject it,
  and it is not listed under **Needs approval**.
* Its ``updates`` and ``obsoletes`` are listed on both decisions,
  marked "Draft — no effect yet".
  The older decision keeps its status.

When the text is ready for review, remove the line.
The catalog picks up the change on its next read,
and the decision then waits for review like any other.
Reviewers decide the version without the flag.

Write ``true`` or ``false``.
A value that YAML does not read as true or false, such as ``"true"``
in quotes or ``soon``, is an error,
and the decision is treated as a draft until you fix it.

Older files
-----------

Files written for earlier versions keep working.
The catalog shows a warning, but nothing breaks.

``deprecates``
   An old name for ``obsoletes``.
   It is treated as ``obsoletes``.
   Rename it when you next edit the file.

``signed-off-by``
   An old, hand-written approval line.
   It is shown as **Legacy sign-off (unverified)** and never counts
   as an approval.
   Approval is recorded in the catalog by a reviewer instead.

``kind: decision``
   No longer needed.
   Remove the line.

Writing an erratum
------------------

An erratum is a separate file that points to the decision it
corrects.
It reports a mistake; it does not change the decision.
Save it beside the decisions, for example under
``doc/decisions/errata/``, using the same date-first file name.
The catalog recognises an erratum by its ``erratum-for`` field, not
by the folder.

uuid : required
   The erratum's own identifier, not the decision's.

erratum-for : required
   The identifier of the decision being corrected.
   It must be a decision of the erratum's own space: a bare
   ``uuid``, or the space's own short name in front.
   An ``erratum-for`` naming another space is a problem in the
   file, and the file is treated as a decision.

type : required
   ``technical`` if the meaning changes, or ``editorial`` for
   wording only.

section : optional
   Where the problem is, such as ``Consequences``.
   It also forms the title when you give none.

draft : optional
   ``true`` while you are still writing the erratum,
   as for a decision (see `Drafts`_).
   Nobody can verify or reject it until you remove the flag.

reported-by : optional
   Who found the problem.
   It is shown as text and is not checked.

date : optional
   The day it was reported, as ``YYYY-MM-DD``.

The body has up to three sections, each started by a level-two
heading:

``## Original text``
   The wording as it is now.
   Leave it out when you are adding something new.

``## Corrected text``
   The wording it should have.
   Required.

``## Notes``
   Why the correction is needed.

.. code-block:: markdown

   ---
   uuid: 103eda7f-dafa-4395-a286-db1488b67d49
   erratum-for: 70cba06c-46f1-4000-a088-0fe467a12a2c
   type: technical
   section: Decision
   reported-by: priya.nair@example.com
   date: 2025-05-01
   ---
   ## Original text

   New internal service-to-service APIs are defined with Protocol
   Buffers and served over gRPC.

   ## Corrected text

   New internal service-to-service APIs are defined with Protocol
   Buffers and served over gRPC; all new internal clients, not only
   new servers, must use the generated stubs.

   ## Notes

   This only clarifies the scope of the original record.

Do not put ``updates`` or ``obsoletes`` in an erratum; they are
ignored.
To replace a decision, write a new decision.

Check your file
---------------

Open the decision in the catalog after it has been collected.
If you cannot find it, look for the file on the **Not indexed** page
(:doc:`not-indexed`).
The title shows how many warnings and errors the file has, and the
**Validation issues** card explains each one in plain words; see
:doc:`reading-a-record`.
The most common causes are:

* The header is not valid YAML, for example a quote that is not
  closed.
* The ``uuid`` is missing, has a typo or is a copy of another
  decision's.
* A date is not written ``YYYY-MM-DD``.
* A link points to an identifier that does not exist, or a bare
  ``uuid`` is meant for another space and needs
  ``<space>:<uuid>``.
* The file is not saved as UTF-8 text.
