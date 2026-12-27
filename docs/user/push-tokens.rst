Showing candidates from CI
==========================

A sync reads one branch.
To let reviewers see a decision while it is still on another branch,
a CI job sends the file to Adriano as a **candidate**.
The job needs a **push token** of the source.
It can only add candidates to this source, and reads nothing.

Create a push token
-------------------

You need to be a manager of the space.

#. Open the space, select **Sources**, then **Push tokens** on the
   source that the published file belongs to.
#. Select **New push token**.
#. Enter a name that says who uses the token, for example "GitLab CI of
   shop", and select **Create token**.
#. Copy the token.
   Adriano shows it only this once.
#. Store it as the secret variable ``ADRIANO_PUSH_TOKEN`` in your CI.

.. figure:: /_static/screenshots/push-tokens.png
   :alt: The page with the push tokens of a source, and a script that
      pushes a candidate.

   The push tokens of a source, with the script for the CI job.

Push from a CI job
------------------

Copy the script from **Push from a CI job** into a job that runs on
branches, and set ``file`` to the changed decision.
The address and the project are filled in already.
The job must not run on the branch that the source reads: Adriano
refuses candidates from it.

After the job, the decision appears in the catalog with the chip
**Candidate**.
When the same text is merged, the verdict on the candidate counts for
the published decision, too.

:doc:`/operator/ci-push` describes the request in detail, with a
complete GitLab job.

Replace a token
---------------

Create a second token, store it in your CI, then **Delete** the first
one.
The list shows when each token was last used.
What was pushed with a deleted token stays.
