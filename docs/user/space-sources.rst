Connecting your decisions
=========================

A **source** tells Adriano where the decision files of a space are.
Adriano reads each source every few minutes, and never writes to it.
The managers of a space add and change its sources on the **Sources**
tab of the space.

.. figure:: /_static/screenshots/space-sources.png
   :alt: The Sources tab of a space with two sources, one OK and one
      with problems in three files.

   Two sources of a space.
   One has files that the catalog can't index.

Add a source
------------

#. Open the space, select **Sources**, then **Add a source**.
#. Choose what to read:

   Git repository
      One repository, for example on GitHub or Forgejo.
      Enter its ``https://`` address.
   GitLab groups or projects
      Many projects of a GitLab server at once.
      Enter the address of the server, then **Groups**,
      **Single projects** or both.
      All projects in a group and its subgroups are read, new ones
      too.
   Folder on a runner
      A folder on the machine of a runner.
      Choose one of the names that the runner offers; an administrator
      sets them up (:doc:`/operator/sources`).

#. Enter a **Name**.
   People see it next to every decision from this source.
#. Enter the **Subfolder** that holds the decisions, for example
   ``doc/decisions``.
   Adriano reads this folder and every folder below it, and takes the
   Markdown files whose names start with a date
   (:doc:`writing-adrs`).
#. Choose an **Access token**; see below.
#. Select **Add source**.
   Adriano starts to read it at once.

.. figure:: /_static/screenshots/source-dialog.png
   :alt: The Add a source dialog, filled in for a group of a GitLab
      server.

   A source for all projects of a GitLab group.

The other fields rarely need a change.
**Branch or tag** is the default branch if it stays empty, and
**Runner** is any runner that can read the source.

Choose an access token
----------------------

None
   For repositories that everybody can read.

Stored in Adriano
   Enter a token of your Git server.
   Read access is enough; for GitLab, use the scopes ``read_api`` and
   ``read_repository``.
   Adriano keeps the token encrypted and never shows it again, but it
   sends the token to the runner that reads the source.
   Another manager can therefore get at it by adding a runner.

Held by a runner
   Enter the name of a token in the configuration of a runner.
   Adriano never gets the token itself.
   This is the safer choice when an administrator, or you, can set up
   the runner (:doc:`runners`).

When a token expires, select **Edit** and **Store another one**.

Same UUID in two sources
------------------------

A UUID names one decision in a space.
If two sources hold a file with the same UUID, the file that was
indexed first stays, and the other one is listed under
:doc:`not-indexed`.
When the first file goes away, a waiting file takes its place.
If several files wait, the order of the sources decides.
Change it with the arrows on each source.

Refresh, change or remove a source
----------------------------------

Sync now
   Reads the source without waiting for the next time.
   :doc:`sources-page` explains the states.

Edit
   Changes the source.
   Its kind can't be changed; add another source instead.

Push tokens
   Lets a CI job send candidates (:doc:`push-tokens`).

Remove
   Takes the decisions of the source out of the catalog, together with
   its candidates and push tokens.
   The files stay where they are.
   Verdicts are kept and count again if a source brings the same
   decisions back to the space.
