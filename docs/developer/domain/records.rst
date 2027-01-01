Records
=======

A *record* is one indexed ADR or erratum, stored as a row of the
``record`` table.
This page covers how a file becomes a row, how rows are identified,
and how they relate to each other.
A file that cannot become a row is listed as not indexed instead;
see `Documents that are not indexed`_.

From file to row
----------------

Discovery
   Runners deliver the files below the ``path`` of the source whose
   names match ``YYYY-MM-DD-*.md``
   (:py:obj:`app.spaces.runners.ADR_FILES`); intake accepts only names
   matching ``^\d{4}-\d{2}-\d{2}-(.*)\.md$``
   (:mod:`app.domain.titles`).
   Other files, such as a ``README.md`` next to the ADRs, are ignored.

Parsing
   :py:obj:`app.domain.records.parse_record` turns the exact bytes into a
   ``ParsedRecord``.
   It never raises for content problems:
   every problem becomes an issue on the document,
   so one broken file never affects another.
   It splits the ``---`` frontmatter, loads it with
   a safe YAML loader that refuses aliases and deep nesting, because a
   few lines could otherwise fill the memory; it validates known fields
   (:mod:`app.domain.validation`) and derives the title and date.

Title
   The ``title`` field, else the first ATX ``#`` heading outside code
   fences, else the humanised filename slug.
   ``title_source`` (``frontmatter``, ``h1`` or ``filename``) records
   which one was used.

Date
   ``decision-date`` only.
   A date taken from the filename prefix is stored with
   ``decision_date_inferred = true`` and always shown as inferred.

Kind
   ``record_kind`` is ``erratum`` when the frontmatter has
   ``erratum-for``, otherwise ``decision``.
   It is derived, never authored; see :doc:`errata`.

Draft
   ``draft`` is true when the frontmatter says ``draft: true``
   (:doc:`/developer/decisions/0026-draft-flag`).
   Only a YAML boolean is accepted
   (:py:obj:`app.domain.fields.parse_flag`);
   any other value is a ``bad_field_type`` error and the record is
   stored as a draft, so a mistyped flag fails closed.
   The flag is part of the digested bytes like every other header
   field.

Rendering
   The Markdown body is rendered with markdown-it-py (CommonMark plus
   tables and strikethrough) and sanitized with nh3 at ingest.
   The stored ``rendered_html`` is safe to embed as-is.

Identity
--------

An ADR is identified by its space and the ``uuid`` authored in
the frontmatter (:doc:`/developer/decisions/0023-uuid-is-the-only-identity`,
:doc:`/developer/decisions/0031-spaces-in-the-database`).
The space is the one of the source of the file.
The ``uuid`` is unique across all sources and projects of a
space, written in lower case, and never invented.
The same UUID in two spaces is two ADRs, and nothing compares
UUIDs across spaces.
:class:`app.domain.identity.AdrId` is the identity in code; its
string form is ``<space>:<uuid>``.
Source, project, path and ref are attributes of a row:
they say where the content was read from, not which ADR it is.

The primary key of ``record`` is ``(space, adr_uuid, kind, ref)``.
URLs and the API address an ADR as ``/spaces/{space}/records/{uuid}``
and a candidate as ``/spaces/{space}/records/{uuid}/candidates/{ref}``.
Approval evidence is keyed by the space, the UUID and a content
digest (:doc:`approval`).

Because the location is an attribute, a file that moves or is renamed
keeps its row, its URL, its history and its approvals.
A sync that finds a held UUID at a new location moves the row;
see `The holder rule`_.

Published and candidate rows
----------------------------

The ``kind`` column separates two states:

published
   Written only by a sync, from the files of a source.
   There is at most one published row per space and UUID
   (``uq_record_published_uuid``).
   A sync deletes the published row of a file that is gone.

candidate
   Written only by CI push intake, from any other ref.
   Unique per ``(space, adr_uuid, ref)``,
   so several candidates of one ADR can exist on different refs
   ("competing candidates").
   A sync never touches candidates.

All rows of one space and UUID are *siblings*:
revisions of one decision, never duplicates of each other.
The detail page lists them as other revisions.

The holder rule
~~~~~~~~~~~~~~~

The file already indexed under a UUID in a space, the *holder*,
keeps it.
:mod:`app.services.sync` applies the rule to every new or changed file
that carries a UUID *U* at a location *L*:

* nobody holds *U*: the file becomes the published row of *U*;
* the row of *U* is at *L*: the row is updated;
* the row of *U* belongs to the same source, but its file is gone or
  carries another UUID now: the row **moves** to *L*, keeping
  ``first_seen_at``, ``previous_digest`` and its approvals;
* otherwise the holder keeps *U* and the file at *L* is listed as not
  indexed with the reason ``duplicate_uuid``.

When a sync releases a UUID that no other file of the source takes, a
file of another source that waited for it takes the record over.
Several waiting files are tried in the order of their sources, then by
project and path.
Of several new files in one sync, the first by project and path wins.
Of new files in different sources, the one whose sync ends first wins.

A file that moves to another source of the space therefore keeps its
approvals, which belong to the space and UUID.
Its row is a new one when the old source is synced first.
A file that moves to a source of another space is a new ADR there; its
approvals stay in the old space.

Each sync and each push holds the lock of the space
(``CatalogStore.lock_space``).

A push follows a narrower rule: it is accepted for a UUID that
nobody in the space holds or whose published holder is in the same
source and project, and refused with
``409 duplicate_uuid`` otherwise
(see :doc:`/operator/ci-push`).
The candidate of the pushed ref counts as a holder too,
so a push never replaces another project's candidate.

Documents that are not indexed
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A document that cannot be indexed is not a record
(:doc:`/developer/decisions/0024-not-indexed-list`).
Intake writes it to the ``not_indexed`` table, keyed by
``(source_id, project, path, ref)``, with its origin (``sync`` or
``push``), its reasons (error issues), the digest of the rejected
content when it could be stored, the ``holder_uuid`` for a duplicate,
the source URL and the first and last time it was seen.

The reasons are issue codes:

``missing_frontmatter``, ``bad_yaml``, ``missing_uuid``, ``bad_uuid``
   The document has no valid UUID, so it has no identity.
   The codes explain why.

``duplicate_uuid``
   Another file of the same space holds the UUID.

``bad_encoding``, ``uuid_mismatch``, ``published_ref_not_allowed``, ``content_too_large``
   A rejected push.
   ``bad_encoding`` also marks a published file that is not valid UTF-8;
   if its UUID can still be read the file stays a record, but a
   blocked one.

Entries are cleared only by intake:

* when a sync indexes a document at that location;
* when the file is gone from its source;
* when its source is removed, whatever the origin of the entry;
* for a push entry, when a successful push or a sync indexes a
  document at the same file location, whatever the ref.

A sync never clears a push entry for not finding the file, because a
source is read from its published branch only.
There is no manual dismiss.
``GET /api/v1/not-indexed`` and ``GET /api/v1/not-indexed/entry``
read the list; both need ``read`` on the space of the entries,
and an entry of another space answers like a missing one.

Revisions and change tracking
-----------------------------

Every content version is stored once in the ``revision`` table,
keyed by its digest (see :doc:`hashing`).
A revision holds the canonical text (BOM removed, LF line endings),
not the raw bytes.
It is immutable and is what diffs and approval evidence refer to,
so a diff never needs the source's Git history.

On each row:

``digest``
   The current content revision.

``previous_digest``
   The digest the row had before its last content change.
   It is the fallback base of a diff when the ADR has no
   decisions.

``updated_at``
   Moves only when the digest changes, so "recently changed" sorting
   reflects content changes.

``last_seen_at``
   Moves on every write by a sync or a push.

``first_seen_at``
   Set once when the row is created.

``change_token``
   A hash of the file's content, link, author and ref, that lets the
   next sync skip unchanged files.

Relationships
-------------

Links are authored as a UUID, which targets the ADR's own space,
or as ``<space>:<uuid>``.
They are resolved when the file is ingested and stored fully
qualified (``"<space>:<uuid>"``) in ``record.links`` JSON
(``app.domain.values.Links``), so a link never matches the same UUID
in another space:

``updates``
   From the newer decision to the earlier decision it updates.

``obsoletes``
   From the replacing decision to the decision it replaces.
   The legacy ``deprecates`` field is merged into it
   (``legacy_alias`` warning).

``corrects``
   From an erratum to the decision it corrects,
   authored as ``erratum-for``.
   It always stays in the erratum's own space; see :doc:`errata`.

``app.domain.relationships.RelationshipIndex`` resolves a link to
``(space, uuid)`` when an ADR with that identity is indexed.
An ADR is represented by its published row, else by its newest
candidate.
An identity names exactly one ADR, so a link either resolves or does
not; there is nothing to choose between.
A link into a space the reader cannot read is *restricted*: it is
not resolved and not reported missing, and the view reveals nothing
about the target.

From resolved links the index derives the inbound links
(*updated by*, *obsoleted by*), the errata of a decision,
and a display status:
``obsoleted`` if an ADR of the same space obsoletes the record,
else ``updated`` if one updates it,
else ``active``.
A link from another space is listed but does not count
(:doc:`/developer/decisions/0032-spaces-decide-for-themselves`).
There is no authored status field
(:doc:`/developer/decisions/0014-derived-display-status`).

The links of a draft are dormant
(:doc:`/developer/decisions/0026-draft-flag`).
They are listed on both ends (``InboundLinkOut.draft`` marks them)
but do not count for the display status.
Whether a linking ADR is a draft is read from its published row,
like its links.

A hidden ADR that updates or obsoletes the record is listed as well.
The store returns that linker redacted in SQL (its space, the
link type and the draft flag only), and the page lists it as a
placeholder; see :doc:`/developer/security`.

Relationships are resolved on the detail request only, from the
published rows that can affect that record plus its own siblings
(:doc:`/developer/decisions/0018-read-time-relationship-issues`).
Candidates of *other* ADRs are never link targets.

Validation issues
-----------------

Each problem is an ``app.domain.issues.Issue`` with a severity
(``error`` or ``warning``), a stable code and a short message meant for
readers.
Per-document issues are found by ``parse_record`` and stored in
``record.issues``; a document without a valid UUID keeps them as the
reasons of its not-indexed entry.
Relationship issues depend on other records and are computed when the
record is read; they are never stored.

Stored at ingest
~~~~~~~~~~~~~~~~

``bad_encoding`` : error
   The bytes are not valid UTF-8.
   The digest falls back to ``sha256-raw-v1`` and the record cannot be
   decided.

``bad_yaml`` : error
   The frontmatter is not valid YAML, or it uses aliases (``*name``) or
   nests values more than 50 levels deep.
   No field is read, so the document also has no UUID and is not
   indexed.

``missing_frontmatter`` : error
   No ``---`` frontmatter block; the document is not indexed.

``missing_uuid``, ``bad_uuid`` : error
   No ``uuid``, or not a valid UUID; the document is not indexed.

``bad_date`` : error
   ``decision-date`` is not an ISO date.

``bad_field_type`` : error
   A known field has the wrong shape,
   for example ``updates`` that is not a list of UUIDs,
   or a ``draft`` that is not a boolean.

``missing_date`` : warning
   No ``decision-date``.

``unknown_field`` : warning
   A frontmatter key the catalog does not understand.

``legacy_alias`` : warning
   ``deprecates`` used; merged into ``obsoletes``.

``legacy_signoff`` : warning
   ``signed-off-by`` present; shown as unverified, never an approval.

``obsolete_kind_field`` : warning
   ``kind: decision`` present; ignored.

``legacy_erratum_format`` : error
   ``kind: erratum`` or a ``corrects`` key: the retired erratum shape.

Erratum-only codes are listed in :doc:`errata`.

Computed when read
~~~~~~~~~~~~~~~~~~

``missing_target`` : warning
   A link's space and UUID match no record.
   It is reported only for links into spaces the reader can read.

``unknown_space`` : warning
   A link names a space that does not exist.
   It is reported only to readers of every space.
   For anyone else the link is a placeholder, like a link into a
   space they cannot read, so a link never reveals which
   space ids exist.

``erratum_target_is_erratum`` : warning
   An erratum's ``erratum-for`` resolves to another erratum.

When a record can be decided
----------------------------

A stored row can be decided unless its file is not valid UTF-8
(:py:obj:`app.services.decisions.approval_blocker`;
:py:obj:`app.services.approval_view.is_approvable` is the same rule as
a flag).
A document without a valid UUID never becomes a record.
Other issues, including errors such as ``bad_date``, are shown but do
not block a decision.
