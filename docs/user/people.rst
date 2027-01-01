Letting people into a space
===========================

The **People** tab of a space shows who has access and why.
There are two ways in:

* An **invitation** makes one person a member.
* A **linked role** lets in everybody who has a role in your company
  login.

Somebody who has both holds the permissions of both.
Only the managers of a space can change its people, and only managers
who are administrators can link roles.

.. figure:: /_static/screenshots/space-people.png
   :alt: The People tab with two members, an open invitation and a
      linked role.

   Members, open invitations and linked roles of a space.

Permissions
-----------

Everybody in a space may read it.
You add two more permissions as needed:

Review
   Accept and reject decisions, and verify errata.

Manage
   Change the settings, the people, the sources and the runners of the
   space.
   It does not include **Review**.

Invite somebody
---------------

#. On the **People** tab, select **Invite somebody**.
#. Choose what the person may do.
   The **Note** helps you to recognise the invitation in the list; only
   managers see it.
#. Select **Create link**, copy the link and send it to the person.
   Adriano shows it only once and sends no mail itself.

The link works once, for the first person who accepts it, and expires
after seven days.
Send it to one person, not to a group.
To stop an invitation that nobody has used yet, select **Withdraw**.

Accept an invitation
--------------------

Open the link and sign in.
The page shows the space and what you will be allowed to do there.
Select **Accept** to join, or **Decline** to leave the invitation
unused.

.. figure:: /_static/screenshots/invitation.png
   :alt: An invitation to the space Payments with the permissions Read
      and Review and the buttons Accept and Decline.

   An invitation to a space.

If the page says that the invitation doesn't work any more, it was
used, withdrawn, or has expired.
Ask the person who sent it for a new one.

Link a role
-----------

A linked role saves you from inviting people one by one, and from
removing them when they change teams.

Nobody is asked before they get in this way.
So linking needs an administrator who also manages the space; the
buttons are missing for everybody else.
If you are none, invite an administrator with the permission
**Manage**.

#. On the **People** tab, select **Link a role**.
#. Enter the name of the role exactly as your company login sends it.
   Your administrators know the names.
#. Choose what people with this role may do, and select **Link role**.

A change of somebody's roles at the company login takes effect when
their session is renewed, usually within minutes.
**Unlink** takes the access away again.

Change or remove access
-----------------------

**Change** sets other permissions for a member or a role (for a role,
only administrators can do this).
**Remove** ends a membership.
The person keeps what a linked role gives them, and the invitations
they created stop working.
What they decided as a reviewer stays valid.

To leave a space yourself, select **Leave space**.

A space always needs a manager: Adriano refuses to remove the last
one.
Make somebody else a manager first.
If a space has lost its managers in another way, an administrator can
appoint a new one (:doc:`admin-page`).
