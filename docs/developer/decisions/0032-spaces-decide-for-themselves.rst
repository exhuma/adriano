0032: The people of a space decide what holds there
===================================================

:Status: Accepted; amends :doc:`0014-derived-display-status`,
   :doc:`0027-namespaces`, :doc:`0028-public-namespaces` and
   :doc:`0031-spaces-in-the-database`.
:Date: 2026-12-30

Context
-------

Everybody who is signed in may create a space
(:doc:`0031-spaces-in-the-database`).
Until now, two things in a space reached beyond it:

* An ADR could update or obsolete one in another space
  (:doc:`0027-namespaces`).
  Whoever has a space could make a decision of another team look
  obsolete.
* A manager could open their space to everybody signed in, or to
  everybody.
  Its ADRs then appear in the search of people and agents who never
  asked for them.

Decision
--------

* **Only links inside a space change the display status.**
  An ``updates`` or ``obsoletes`` from another space is shown on both
  ADRs and says that the status is unchanged.
  This holds for hidden linkers as well.
* **The people of the older ADR follow with an ADR of their own.**
  It obsoletes theirs and names the one in the other space.
  History only grows: nobody changes an old ADR or the space of
  somebody else.
* **Only an administrator who manages the space opens it to others.**
  Every manager can close it, and change the other settings of an open
  space.

Alternatives considered
-----------------------

A request that the other team accepts
   Needs a new state, notifications and permissions, for something that
   one short ADR does as well.
   That ADR also records why the team agreed.

Trust between two spaces as a setting
   The status would depend on something that the ADRs do not show.

Consequences
------------

* A decision never looks obsolete before its own team says so.
  The link shows readers that another team sees it differently.
* If the other team does not follow, the older ADR stays active.
* Without ``ADRIANO_OIDC_ADMIN_ROLES``, no space can be opened.
