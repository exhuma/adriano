Screenshot inventory
====================

Working list for documentation authors.
This file is excluded from the build.
Every image of this folder is listed here and used by one page; remove
an image together with its last use.

How they were taken
-------------------

All images were taken on 2026-12-27 from ``task demo`` with a headless
Chromium: light theme, 1280 pixels wide, 390 pixels for a phone, and as
high as the content needs.
The dialogs ``space-new.png`` and ``source-dialog.png`` are cropped.
On top of the demo data:

- The four files of ``samples/candidates`` were pushed.
- The spaces got a description, and Olga created the space
  ``web-shop`` with a GitLab source that nothing answers.
- Rob joined ``payments`` with an invitation; another one is open.
- Rob accepted the Redis candidate and the REST gateway, rejected the
  Kafka candidate and verified the Stripe erratum.
- The Redis file was then copied into the ``platform`` folder, and the
  REST gateway got one more paragraph.

The test users are Rita Reader, Rob Reviewer, Olga Operator and Ada
Admin.

Signing in
----------

search-signed-out.png
   The catalog without a session.
   Used by ``user/signing-in.rst``.
signin.png
   The sign-in screen of a page that needs a session.
   Used by ``user/signing-in.rst``.
user-menu.png
   The menu of Ada with user id, theme and sign-out.
   Used by ``user/signing-in.rst``.
theme-dark-record.png
   A record in the dark theme, as Rob.
   Used by ``user/signing-in.rst``.

Search
------

search-landing.png
   The search page without a query, as Rita.
   Used by ``user/searching.rst``.
search-query-candidate.png
   A search for "Redis" with one candidate, as Rita.
   Used by ``user/searching.rst``.
search-filters-active.png
   Three active filters: space, source and state, as Rob.
   Used by ``user/searching.rst``.
search-show-errata.png
   **Show** set to **Errata**, as Rob.
   Used by ``user/searching.rst``.
mobile-search.png
   The search page on a phone, as Rita.
   Used by ``user/searching.rst``.
search-needs-approval.png
   The filter **Needs approval**, as Rob.
   Used by ``user/reviewing.rst``.

Records
-------

record-pending-reviewer.png
   A pending decision with Accept and Reject, as Rob.
   Used by ``user/reading-a-record.rst``.
record-obsolete-with-errata.png
   An obsolete decision with an erratum, as Rob.
   Used by ``user/reading-a-record.rst``.
record-stale-banner.png
   The banner after a failed sync, as Rob.
   The ``payments`` folder was renamed for it.
   Used by ``user/reading-a-record.rst``.
review-accepted-published.png
   An accepted decision with its earlier candidate, as Rob.
   Used by ``user/reading-a-record.rst``.
record-legacy-warnings.png
   A record with two warnings about old fields, as Rob.
   Used by ``user/reading-a-record.rst``.

Reviewing
---------

review-accept-dialog.png, review-reject-dialog.png
   The two dialogs with a comment, as Rob.
   Used by ``user/reviewing.rst``.
review-accepted-candidate.png
   A candidate right after its acceptance, as Rob.
   Used by ``user/reviewing.rst``.
review-diff.png
   A decision that changed since its acceptance, with the diff, as Rob.
   Used by ``user/reviewing.rst``.
record-reader-no-decision.png
   A candidate without buttons, as Rita.
   Used by ``user/reviewing.rst``.
erratum-page-reviewer.png, erratum-verify-dialog.png
   An erratum that waits for verification, as Rob.
   Used by ``user/reviewing.rst``.

Errata
------

erratum-section-on-decision.png
   The errata of a decision, as Rob.
   Used by ``user/errata.rst``.
erratum-proposed-on-decision.png
   A proposed erratum on a decision, as Rob.
   Used by ``user/errata.rst``.
erratum-page-reader.png
   An erratum as Rita sees it.
   Used by ``user/errata.rst``.
mobile-record-with-errata.png
   An obsolete decision with an erratum on a phone, as Rita.
   Used by ``user/errata.rst``.

Spaces
------

spaces.png, space-new.png, space-settings.png
   The list of spaces, the dialog for a new one and the Overview tab,
   as Olga.
   Used by ``user/spaces.rst``.
space-people.png
   Members, invitations and linked roles, as Olga.
   Used by ``user/people.rst``.
invitation.png
   The page of an invitation, as Rita.
   Used by ``user/people.rst``.
space-sources.png, source-dialog.png
   The Sources tab and the dialog for a new source, as Olga.
   Used by ``user/space-sources.rst``.
space-runners.png
   The Runners tab, as Olga.
   Used by ``user/runners.rst``.
push-tokens.png
   The push tokens of a source, as Olga.
   Used by ``user/push-tokens.rst``.

Sources and administration
--------------------------

sources-overview.png
   Sources that are OK, have problems or failed, as Olga.
   Used by ``user/sources-page.rst``.
not-indexed.png
   The Not indexed page, as Rita.
   Used by ``user/not-indexed.rst``.
admin.png
   The page for administrators, as Ada.
   Used by ``user/admin-page.rst``.
