Signing in
==========

Where your administrators made a namespace public, you can browse its
published decisions without signing in.
You need to sign in for everything else, and for any namespace that
is not public.
This page explains what you can do signed out and signed in, and how
to change the look of the application.

.. figure:: /_static/screenshots/signin-dev-signin.png
   :alt: The adriano sign-in screen with a shield icon, the heading
      "Sign in to browse the decision catalog" and a Dev sign-in
      button.
   :width: 90%

   The sign-in screen.
   You see it when nothing in the catalog is public, or when you open
   a page that needs a session.

.. note::

   Some screenshots in this guide show a "DEV LOGIN" label in the
   top bar or a "Dev sign-in" button.
   Your installation has neither, only the **Sign in** button.

Browsing without signing in
---------------------------

If your administrators made a namespace public, the catalog opens
without a login.
You can search, open published decisions and corrections, and follow
the links between them.
You see what a decision says and whether it was accepted or rejected,
and when.
You do not see who decided it, or the comment they gave.
A **Sign in** button sits in the top bar, and next to anything that
needs a session: "Sign in to compare revisions" on a decision, and
the "Sign in to see more" hint when a page is not found.
It means the page does not exist for you now; it may exist for you
once you sign in.

Some pages always need a session: the **Sources** page and the
**Not indexed** page (:doc:`sources-page`, :doc:`not-indexed`).
Signed out, they show the sign-in screen.
Candidates (proposals) and the buttons to decide are for signed-in
readers and reviewers.
If nothing is public, you see the sign-in screen on every page, and
nothing else.

Sign in
-------

#. Open the catalog address your team gave you.
#. Select **Sign in**.
#. Use your usual company login.

You return to the catalog when the login is done.
You stay signed in when you reload the page or open a new tab.
You are asked to sign in again after a period without activity,
or after the maximum session length your administrators set.
To leave, open the menu with your name and select **Sign out**.
Signing out also ends your session at the company login, so the next
sign-in asks for your credentials again.

What you are allowed to do
--------------------------

Your role decides what you can do.
There are three roles, and one person can hold several.
Without a role, or in a namespace your roles do not cover, you see
the public namespaces only, as a signed-out visitor does.

Reader
   You can search and read every decision and erratum of the
   namespaces you may read (see :doc:`concepts`).
   You see the status of each one, but you cannot decide.
   Where a reviewer would see **Accept** and **Reject**, you see
   "Only reviewers can approve this."

Reviewer
   You can do everything a reader can, and you can accept or reject
   decisions and verify or reject errata in the namespaces where
   you are a reviewer and may read.
   See :doc:`reviewing`.

Operator
   You can do everything a reader can, and you can ask the catalog
   to read the sources of your namespaces again.
   See :doc:`sources-page`.
   Being an operator does not make you a reviewer.

Roles are set by your administrators, not in the application.
They grant a role access per namespace, so a role may read one
namespace and not another.
If you cannot do something you expect to, ask them.

Change the theme
----------------

#. Open the menu with your name (on a phone, the **Open menu**
   button).
#. Under **Theme**, choose **Light**, **Dark** or **System**.

**System** follows your device setting.
The choice is remembered in your browser.

.. figure:: /_static/screenshots/theme-dark-record.png
   :alt: A decision record page in the dark theme with light text on
      a dark background and a blue Accept button.
   :width: 90%

   A decision page in the dark theme.

Next: :doc:`concepts`.
