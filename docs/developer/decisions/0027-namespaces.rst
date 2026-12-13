0027: Namespaces scope identity, access and approval
====================================================

:Status: Accepted; amends :doc:`0001-governance-first-scope`,
   :doc:`0009-single-config-file`, :doc:`0010-oidc-resource-server`,
   :doc:`0019-approval-state-derived-on-read` and
   :doc:`0023-uuid-is-the-only-identity`.
   Amended by :doc:`0028-public-namespaces`: a namespace can be public,
   and ``adriano:signed-in`` grants every signed-in user.
:Date: 2026-12-13

Context
-------

One Adriano instance is meant to serve several groups.
Until now every signed-in user with ``read`` saw every ADR,
every search hit, every link and every file on the Not indexed list,
and every reviewer of the one global approval policy could decide any
ADR.
A group whose decisions are confidential,
or that approves only its own ADRs,
could not use a shared instance.

Separate instances per group would isolate them,
but links between groups are expected to grow.
Showing another instance's data would need access checks between
servers, which is harder to get right than inside one process.

Decision
--------

Namespaces are a first-class part of the catalog.

* **Configuration.**
  ``catalog.yaml`` declares ``namespaces``.
  Each namespace has an ``id``, a ``title``, its grants and the id of
  its approval policy.
  Approval policies are declared once, in a top-level
  ``approval_policies`` list, and several namespaces may share one.
  There is no default policy and no tenant level.
  Every source registration names exactly one ``namespace``.
  A GitLab group that holds several groups' projects is split into one
  registration per namespace.
* **Identity.**
  An ADR is identified by ``(namespace, uuid)``.
  Within a namespace the rules of :doc:`0023-uuid-is-the-only-identity`
  apply unchanged:
  the holder keeps its UUID, and a moved file keeps its row and
  approvals.
  The same UUID in two namespaces is two ADRs.
  No check, message or status code compares UUIDs across namespaces.
* **A registration stays in its namespace.**
  Once stored, a registration keeps its namespace.
  If ``catalog.yaml`` moves it to another one,
  the registration is disabled with a configuration error;
  moving a project means a new registration id.
* **Access.**
  A grant gives IdP roles ``read`` or ``operate`` on a namespace.
  A top-level ``access`` block grants roles on every namespace,
  for administrators.
  Nothing is visible without a grant.
  ``operate`` does not imply ``read``.
* **Approval.**
  Each namespace is decided under its own policy.
  Deciding an ADR needs ``read`` on its namespace and eligibility
  under that namespace's policy.
  Every decision records its namespace and the policy id and version
  it was taken under.
  The draft rule of :doc:`0026-draft-flag` still comes first.
* **Links.**
  A link without a namespace (``updates: [<uuid>]``) targets the
  linking ADR's own namespace.
  A link to another namespace is qualified: ``<namespace>:<uuid>``.
  A reader who cannot read the target's namespace sees a placeholder
  that names the namespace, without title, status or path.
  An ``obsoletes`` or ``updates`` from a namespace the reader cannot
  see still changes the target's display status,
  and the linking ADR is shown as such a placeholder:
  hiding it would present a replaced decision as current.
* **Errata stay in their namespace.**
  A ``corrects`` link to another namespace is a record issue,
  and the file is treated as a decision.
* **Enforcement.**
  Every read method of the storage port takes the caller's
  visibility and filters by it;
  the caller cannot leave it out.
  A guard test checks the port.
  A record, registration or Not indexed entry the caller cannot see
  answers ``404``, exactly like one that does not exist.
* **Addresses.**
  Records live at ``/ns/{namespace}/records/{uuid}`` and
  ``/ns/{namespace}/records/{uuid}/candidates/{ref}``,
  in the API and in the web UI.
  Search spans every namespace the caller can read and offers a
  namespace filter.
* **Push intake.**
  A push token belongs to one registration,
  so a pushed candidate lands in that registration's namespace.
  Push bodies do not name a namespace.

Rejected alternatives:

* Grants keyed by role (``rbac.roles.<role>.<namespace>``).
  Per-namespace blocks answer "who can see this namespace?" in one
  place, which is the question an audit asks.
* One instance per group.
  Links across groups would need access checks between servers.
* A default policy inherited by namespaces without one.
  A forgotten policy would silently apply someone else's reviewers.

Consequences
------------

* A group can share an instance without exposing its ADRs,
  its rejected files or the titles of its decisions.
* Links across namespaces reveal that a link exists and which
  namespace it points to, but nothing about the target.
* Revisions stay content-addressed and shared by digest.
  They are only reachable through a row or entry the caller can see.
* The configuration grows: every namespace needs grants and a policy.
  ``check-config`` reports a namespace without a valid policy,
  a registration without a known namespace and a reviewer role that
  cannot read a namespace its policy covers.
* Moving a project to another namespace makes new ADRs there;
  their approvals stay with the old namespace.
* All registrations still share one database login;
  isolation is enforced by the application, not by the database.
