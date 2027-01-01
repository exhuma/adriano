Administration
==============

Administrators look after the runners that all spaces share, and help
when a space has lost its managers.
Being one gives you no access to the content of any space.
In a space that you also manage, you can link roles
(:doc:`people`) and open the space to others (:doc:`spaces`).
Your company login decides who is an administrator
(:doc:`/operator/authentication`).

Select **Admin** in the top bar.
Only administrators see it.

.. figure:: /_static/screenshots/admin.png
   :alt: The Administration page with the shared runners and the form
      to appoint a manager.

   The Administration page.

Shared runners
--------------

A shared runner reads the sources of every space that accepts shared
runners.
**New runner** adds one, in the same steps as for a space
(:doc:`runners`).

The runner that is "part of Adriano" is built in.
If you delete it, it returns when Adriano restarts, unless it is
switched off in the settings of the server
(:envvar:`ADRIANO_BUILT_IN_RUNNER`).

Appoint a manager
-----------------

Use this when nobody is left to manage a space.

#. Ask the new manager for their user id.
   They find it as **Your user id** in the menu with their name.
#. Enter the **Short name of the space**, the **User id** and the
   **Name**, which the list of members shows.
#. Select **Appoint**.

.. warning::

   Whoever you appoint can read everything in the space and change it.
   The people of the space see the new manager in their list of
   members.
