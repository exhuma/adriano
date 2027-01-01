Running your own runner
=======================

A **runner** is the program that reads the sources and hands the files
to Adriano.
Usually you need not think about it: most installations have a shared
runner that reads the sources of every space.

Set up a runner for your space when:

* the shared runners can't reach your Git server;
* you want to keep an access token on your own machine;
* the decisions are in a folder on your own machine.

Whoever manages a space sees its runners on the **Runners** tab, with
the shared ones it may use.

.. figure:: /_static/screenshots/space-runners.png
   :alt: The Runners tab with a runner of the space that never
      connected and the built-in shared runner that is online.

   A new runner of the space, and the shared one.

Add a runner
------------

The machine needs Docker, and must reach both Adriano and your Git
server.
Adriano never connects to it, so it can stand behind a firewall.

#. On the **Runners** tab, select **New runner**.
#. Enter a name, for example that of the machine, and select
   **Create runner**.
#. On the machine, write a file ``runner.toml`` with the servers that
   the runner may read from, for example:

   .. code-block:: toml

      [hosts."git.example.com"]
      spaces = ["*"]

#. Copy the command and run it in the folder of this file.
   It contains the token of the runner, which Adriano shows only this
   once.
#. Select **Done**.
   After a few seconds the runner is **Online**.

The runner now reads the repositories of the space on these servers that
need no access token.
The file can name folders and access tokens, too.
The `documentation of the runner
<https://github.com/exhuma/purveyor/blob/v0.4.0/docs/runner.md>`__
describes its format.

To make sure that only this runner reads your sources, switch off
**Accept shared runners** on the **Overview** tab.
To use it for one source only, choose it as the **Runner** of that
source.

Remove a runner
---------------

Select **Delete**.
The token stops working at once; then stop the program on its machine.
Sources that no other runner can read keep their decisions, but are
not updated any more.

If you lose the token, delete the runner and add a new one.
