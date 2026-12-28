Pushing candidates from CI
==========================

A sync only sees the published branch.
To show a decision record while it is still under review,
for example on a merge-request branch, a CI job can *push* it to
Adriano as a **candidate**.
Reviewers can then accept or reject it before it is published.
When the identical file later appears on the published branch,
the next sync recognises it and the earlier decision carries over.
A candidate belongs to the ADR with the same ``uuid`` in the space of
the source, wherever the file lives.

Push works for every type of source, folders included.
Any job or script that can send an HTTP request can push.

Pushes never change published records and never touch the approval
history.
A push is accepted for a UUID that no published record of the
space holds, or whose record is in the same source and project as the
push.
A UUID held by another project or source of that space is
refused, so one project cannot add candidates to another project's
ADR.
The same UUID in another space is another ADR and no conflict.

Push tokens
-----------

A push token belongs to one source.
It can only submit candidates to that source, and gives no read
access.
The managers of a space create and delete the tokens of its sources.

#. Open the **Sources** tab of the space, select **Push tokens** on the
   source, then **New push token** (:doc:`/user/push-tokens`).
   Adriano shows the token once and stores only its fingerprint.
#. Store it as a masked, protected CI variable in the projects (or the
   group) that push, for example ``ADRIANO_PUSH_TOKEN``.

The list of tokens shows when each one was last used.
To rotate a token, create a second one, switch the CI variable, and
delete the first.
A deleted token stops working at once.

The push request
----------------

``PUT /api/v1/candidates`` with the push token as bearer token and a
JSON body:

``project`` : required
   The project, as the records of the source show it: for GitLab the
   full project path, otherwise the name of the repository or folder.
   It must belong to the source of the token.
   A new ``git`` or ``folder`` source knows its project after the
   first sync.
``adr_uuid`` : required
   The ``uuid`` from the record's frontmatter.
   It must match the content.
   Together with the space of the source it is the identity of
   the ADR; ``project`` and ``path`` say where the file lives.
``ref`` : required
   The ref the content comes from, for example a branch.
   It may not be the branch that the source reads.
``content`` : required
   The complete Markdown file, at most 1 MiB.
``path`` : optional
   The file's path inside the project, ending in ``.md``.
   Send it, so the candidate shows the right location and the title
   or date can be taken from the file name.
``delivery_id`` : optional
   A unique ID of this CI run, such as the pipeline ID.
   A retried job with the same ID gets the earlier answer instead of
   a second submission.
``author`` : optional
   The author's email address.
   Send it unless the space lets authors approve their own work: it is
   the only way Adriano can tell that a reviewer is the author.

``PUT`` creates the candidate or replaces the previous content for
the same ``adr_uuid`` and ref.
``POST`` with the same body only creates, and answers
``409 candidate_exists`` if the candidate is already there.

Example script
~~~~~~~~~~~~~~

The page **Push tokens** of a source shows a script for this source,
which needs curl, git and jq.
The source tree ships ``samples/push-candidate.sh``, which needs Python
instead of jq:

.. code-block:: sh

   export ADRIANO_API_BASE_URL=https://adriano.example.com
   export ADRIANO_PUSH_TOKEN=<push token>
   samples/push-candidate.sh \
     doc/decisions/2026-01-05-use-redis-for-caching.md \
     my-project feature/redis-cache "$CI_PIPELINE_ID" \
     doc/decisions/2026-01-05-use-redis-for-caching.md

Its arguments are the file, the project, the ref, and optionally the
delivery ID and the path.

Example: GitLab CI job
~~~~~~~~~~~~~~~~~~~~~~

The same request from a GitLab CI job.
Other CI systems work the same way:
send the same body, or call the example script above.

.. code-block:: yaml

   push-adr-candidate:
     stage: review
     rules:
       - if: '$CI_COMMIT_BRANCH != $CI_DEFAULT_BRANCH'
         changes: [doc/decisions/**/*.md]
     script:
       - |
         python3 - <<'PY'
         import json, os, pathlib, urllib.request

         path = pathlib.Path("doc/decisions/2026-01-05-use-redis-for-caching.md")
         body = json.dumps({
             "project": os.environ["CI_PROJECT_PATH"],
             "adr_uuid": "b87a5fc5-a48f-49cb-a029-ac1f7c56c717",
             "ref": os.environ["CI_COMMIT_REF_NAME"],
             "content": path.read_text(encoding="utf-8"),
             "path": str(path),
             "delivery_id": os.environ["CI_PIPELINE_ID"],
             "author": os.environ["GITLAB_USER_EMAIL"],
         }).encode("utf-8")
         req = urllib.request.Request(
             "https://adriano.example.com/api/v1/candidates",
             data=body,
             method="PUT",
             headers={
                 "Authorization": f"Bearer {os.environ['ADRIANO_PUSH_TOKEN']}",
                 "Content-Type": "application/json",
             },
         )
         print(urllib.request.urlopen(req, timeout=10).read().decode())
         PY

Pushing an erratum
~~~~~~~~~~~~~~~~~~

An erratum (a correction to a published decision) is pushed the same
way.
An erratum corrects an ADR of its own space only, so push it
with a token of a source of that space.
Use the erratum file's own ``uuid`` as ``adr_uuid``, not the uuid of
the decision it corrects,
and send its real ``path`` (for example under ``errata/``),
so the candidate sits where the erratum will be once published.

What the answer means
---------------------

``201``
   A new candidate was created.
``200``
   The candidate already existed and was replaced or was unchanged;
   with ``"deduplicated": true``, the ``delivery_id`` was seen before
   and nothing was submitted again.

A successful answer looks like this:

.. code-block:: json

   {"space": "platform", "adr_uuid": "0b6c2f4e-...",
    "ref": "feature/redis-cache",
    "digest": "sha256-v1:a0b7e2...",
    "created": true, "updated": false, "deduplicated": false,
    "issues": [],
    "catalog_path":
      "/spaces/platform/records/0b6c2f4e-.../candidates/feature/redis-cache"}

``catalog_path`` is the candidate's page in the web UI, as a path
below the address of Adriano:
``/spaces/{space}/records/{adr_uuid}/candidates/{ref}``.
``issues`` lists problems in the file that do not block the push,
such as a broken link; reviewers see them too.

Errors carry a ``code`` and a ``hint``:

``401 not_authenticated``
   No token was sent.
``401 invalid_push_token``
   The token is not a push token, or it was deleted.
``403 project_out_of_scope``
   The project does not belong to the source of the token.
``409 candidate_exists``
   ``POST`` only: the candidate already exists; use ``PUT``.
``409 duplicate_uuid``
   Another project or source of the same space already
   holds the ``adr_uuid``.
   Give the file its own UUID.
   The answer does not say where the UUID is held.
``413 payload_too_large``, ``413 content_too_large``
   The request or the file is too large (file limit 1 MiB).
``422 invalid_request``
   The body is not valid JSON, misses a field or has an unknown one.
``422 published_ref_not_allowed``
   ``ref`` is the branch the source reads; candidates come from other
   branches.
``422 invalid_document``
   The file has no usable frontmatter or uuid; the answer lists the
   problems.
``422 uuid_mismatch``
   ``adr_uuid`` differs from the uuid in the file.
``422 bad_encoding``
   The content is not valid text.

Rejected pushes in the not-indexed list
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A push refused for a reason that concerns the document is also listed
on the **Not indexed** page, with the project, path and ref of the
push and, when it could be stored, the content
(:doc:`not-indexed`).
That covers ``422 invalid_document``, ``422 uuid_mismatch``,
``422 published_ref_not_allowed``, ``422 bad_encoding``,
``413 content_too_large`` and ``409 duplicate_uuid``.
Authentication and project errors, malformed requests and
``409 candidate_exists`` are not listed.

The entry clears by itself when a later push for the same location
succeeds, or when a sync indexes a document at that file location.
Repeated refusals of one location keep a single entry.

.. note::

   When a source names no ``ref``, Adriano does not know the name of
   the default branch, so it accepts a push from that branch as a
   candidate.
   Limit the CI job to other branches, as in the example above.
