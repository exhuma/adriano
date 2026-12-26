Checking and refreshing sources
===============================

The **Sources** page shows where the catalog reads its decisions
from, and whether the last read worked.
It is meant for operators.
Use it when a decision is missing or looks out of date.

The page lists the sources of the namespaces you may read or
operate.
Only operators of a namespace see the controls to refresh its sources
and the technical details of a problem in them.
Each namespace has its own runner, the background process that reads
its sources; the page shows whether it is running.
For the other sources, a failed, partial or disabled source shows
"Problem details are shown to operators of this namespace." in place
of the details.

Open the page
-------------

Select **Sources** in the top bar (on a phone, it can be under
**More**).
The link appears only if you hold the ``read`` or ``operate``
permission on some namespace.
Each row is one source.

Registration
   The name of the source.

Namespace
   The namespace whose decisions the source supplies.

Type
   What kind of source it is.

Intake
   How decisions arrive: by regular reading ("poll"), by being
   pushed from a pipeline, or both.

Published ref
   The branch or label the catalog treats as published.

Status
   The result of the last attempt; see below.

Last attempt, Last success
   When the catalog last tried to read the source, and when it last
   succeeded.

Not indexed
   How many files of this source the catalog could not index, for
   example "2 not indexed".
   The link opens the :doc:`not-indexed` list for this source.
   A source with no such files shows "None".

.. figure:: /_static/screenshots/sources-operator-ok.png
   :alt: The Sources table with one filesystem source marked OK, with
      Poll now and Poll all buttons.

   A healthy source.

Check that a runner is reading
------------------------------

Above the table, one chip per namespace that has a source the catalog
can read shows the state of that namespace's runner:

"<Namespace>: Runner OK"
   The runner is running and checked in recently.

"<Namespace>: Runner not responding"
   The runner has not checked in for a minute or more.
   It may be stuck or restarting.

"<Namespace>: Runner stopped"
   The runner shut down on purpose.

"<Namespace>: No runner"
   No runner has ever checked in for this namespace.

Point at a chip to see when the runner last checked in and when it
reads the namespace next, or when it stopped.

When a request is waiting and its runner is not OK, a warning below
the table says
"No runner for <Namespace> is checked in; the poll waits until one
starts."
The request is not lost; it runs as soon as a runner starts.
Ask whoever runs your Adriano deployment to start the runner
(:doc:`/operator/polling`).

Read the status
---------------

OK
   The last read worked.

Partial
   The last read worked only in part; some files may be missing.

Failed
   The last read failed.
   The catalog keeps showing what it already had, and does not
   delete anything.

Disabled
   The source is switched off, usually because of a setup problem.

Never polled
   The catalog has not tried to read it yet.

A source that has not been read for a while is marked stale, with
the note "Stale — past the freshness threshold."
Decisions from a stale source carry a banner saying they may be out
of date.

Refresh a source
----------------

Each runner reads its namespace on a schedule, but you can ask for it
now.

#. Select **Poll now** in the source's row to read that source, or
   **Poll all** above the table to read every source of the
   namespaces you operate (one request per namespace).
#. Watch the button.
   It says **Polling…** while the runner reads, or **Queued** while
   the request waits because the runner is busy or not running.
   Point at it to see what it waits for.
   You can select it again once the read has ended.
#. Read the message at the bottom of the page.
   It says that the poll finished, or that it failed and why.
#. Check **Status** and **Last success**.

Asking again while a request is still queued does not queue another
one; both requests are answered by the same read.

Sources that only receive pushed files show **Not pollable**
instead of the button.
Readers of a namespace who do not operate it see no button at all.
**Poll all** reads the sources of the namespaces you operate.

When something is wrong
-----------------------

Operators of the source's namespace see a message under the row with
a headline such as "Couldn't reach the source", the technical
details, and a hint for what to do next.
Typical hints are to check the connection, the credentials or the
path, and then to poll again.

A source whose access token is missing shows the problem
``token_env_missing``, with the hint to set the access token's
environment variable for this namespace's runner and to restart it,
then to poll again.
The source stays enabled, and the read is a failed one, so the
catalog keeps what it already had and anything pushed to the source
still arrives.
Setting the variable is a task for whoever runs your deployment
(:doc:`operator guide </operator/index>`).

.. figure:: /_static/screenshots/sources-poll-failed.png
   :alt: The Sources table with a red Failed status and a message
      below the row explaining the source could not be reached and
      how to fix it.

   A failed read, with its explanation and a hint.

On a narrow screen or when zoomed in, the table drops its less
important columns, and the page stays readable without sideways
scrolling.

.. figure:: /_static/screenshots/sources-zoom-200.png
   :alt: The Sources page at 200 percent zoom, with the table still
      readable without horizontal scrolling.
   :width: 70%

   The Sources page at 200 percent zoom.
