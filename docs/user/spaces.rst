Setting up a space
==================

A space holds the decisions of one team, together with the people who
read and review them.
Whoever creates a space manages it.

Select **Spaces** in the top bar to see the spaces you have access to,
who sees each one, and what you may do there.
Signed out, the page lists the public spaces.

.. figure:: /_static/screenshots/spaces.png
   :alt: The Spaces page with three spaces, who sees each one and what
      the signed-in user may do there.

   The spaces of a person who manages three of them.

Create a space
--------------

#. Select **Spaces**, then **New space**.
   If the button is missing, your administrators decide who may create
   spaces; ask them.
#. Enter a **Name** and, if you like, a **Description**.
#. Check the **Short name**.
   It is part of the address of every decision in the space, and
   decisions of other spaces use it in their links.
   Nobody can change it later, or use it again for another space.
#. Select **Create space**.

.. figure:: /_static/screenshots/space-new.png
   :alt: The New space dialog with a name, a short name and a
      description.

   The short name follows from the name until you change it.

The space is empty, and nobody else sees it.
Three steps are left:

* tell Adriano where the decisions are: :doc:`space-sources`;
* let people in: :doc:`people`;
* check the settings below.

Change the settings
-------------------

Open the space and change the settings on the **Overview** tab, then
select **Save**.

.. figure:: /_static/screenshots/space-settings.png
   :alt: The Overview tab of a space with its name, description, who
      sees it, and the settings for approval and runners.

   The settings of a public space.

Who sees the space
~~~~~~~~~~~~~~~~~~

Only an administrator who also manages the space can open it to others.
Every manager can set it back to **Members only**.
If you need an open space, invite an administrator as a manager
(:doc:`people`).

Members only
   Only the people and roles on the **People** tab see the space.
   Nobody else learns that it exists.
   A new space starts like this.

Everybody signed in
   Everybody who can sign in reads everything in the space, also
   candidates.

Public
   Everybody sees the published decisions, even without signing in.
   Candidates, the names of reviewers and their comments stay with the
   people of the space.

Approval
~~~~~~~~

ADRs need approval
   Reviewers accept or reject each decision (:doc:`reviewing`).
   Without this setting, a decision counts as soon as it is published.

Authors may approve their own work
   Suits a person alone or a very small team.
   Without this setting, the catalog refuses a verdict from the author
   of a draft.
   It knows the author only when a CI job sent the draft and named one
   (:doc:`/operator/ci-push`).
   A decision read from a source has no author, so nobody is refused.

Runners
~~~~~~~

Accept shared runners
   The runners that your administrators look after may read the sources
   of the space.
   Without this setting, the space needs a runner of its own
   (:doc:`runners`).

Delete a space
--------------

Select **Delete space** at the end of the **Overview** tab and type
the short name to confirm.
The space, its sources, its members and its records are gone; the
files in your repositories stay.

You can delete a space only while nobody has accepted or rejected a
decision in it, because that history is kept for good.
To retire such a space, set it to **Members only**, remove its sources
and remove the people.
