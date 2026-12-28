Checking and refreshing sources
===============================

The **Sources** page shows where the catalog reads its decisions
from, and whether the last read worked.
Use it when a decision is missing or looks out of date.

Select **Sources** in the top bar (on a phone, it can be under
**More**).
The page lists the sources of the spaces you may read.
The managers of a space also see what is wrong with a source, and can
refresh it.

What the page shows
-------------------

Each row is one source, with its space and its kind: Git, GitLab or a
folder.

Status
   The result of the last sync; see below.

Last sync, Last success
   When the catalog last read the source, and when it last succeeded.

Not indexed
   How many files of this source the catalog could not index.
   The number opens the :doc:`not-indexed` list for this source.

.. figure:: /_static/screenshots/sources-overview.png
   :alt: The Sources table with two sources marked OK, one with
      problems in three files, and one that failed.

   Sources in different states, as their manager sees them.

Read the status
---------------

OK
   The last sync worked.

Problems
   The last sync worked, but not for everything: some files could not
   be indexed (:doc:`not-indexed`), or one of several projects could
   not be read.

Failed
   The last sync failed.
   The catalog keeps showing what it already had, and does not
   delete anything.

Never synced
   The catalog has not read it yet.

A note below the status says what is going on now:

"Sync queued", "Syncing…"
   Somebody asked for a sync, or it is time for the next one.

"Waiting for a runner that can read this source"
   Nothing has read the source for some minutes, because no program
   that can do so is running.
   Ask whoever runs your Adriano (:doc:`/operator/sources`).

"Not up to date"
   The last success was a while ago.
   Decisions from such a source carry a banner that says so.

Refresh a source
----------------

The catalog reads every source again after a few minutes, unless its
manager chose another interval.
A manager doesn't have to wait:

#. Select **Sync now** in the row of the source.
#. The button shows that the sync is running.
   You can leave the page; the sync goes on.
#. Check **Status** and **Last success**.

When something is wrong
-----------------------

A source with problems lists them in the row below it.
Only the managers of the space see them; everybody else reads "The
managers of this space can see the details."
Each problem names the project or file and what happened, for example
that the server refuses the access token.
The link in the **Space** column leads to the space, where its
managers can correct the source (:doc:`space-sources`).
:doc:`/operator/troubleshooting` explains the common problems.
