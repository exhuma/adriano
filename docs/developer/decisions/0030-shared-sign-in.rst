0030: Sign-in through the shared library turnstile
==================================================

:Status: Accepted; supersedes :doc:`0011-dev-auth-bypass`, supersedes
   :doc:`0010-oidc-resource-server` and
   :doc:`0022-backend-for-frontend-session` in part, and amends
   :doc:`0007-approval-outside-markdown`,
   :doc:`0021-extra-ca-certificates` and :doc:`0028-public-namespaces`.
:Date: 2026-12-27

Context
-------

:doc:`0022-backend-for-frontend-session` gave Adriano its own OIDC
client, token validation, session store, cookies and CSRF check.
Other applications need the same, and security-sensitive code that
exists in several copies gets its fixes in one of them.

The development sign-in (:doc:`0011-dev-auth-bypass`) was a second way
in, next to the real one.
It needed gates in the backend, the router and the frontend build to
stay out of production, and developers never used the sign-in that
people use.

Agents, such as coding assistants, had no way to read the catalog.

Decision
--------

#. **The library runs the sign-in.**
   `turnstile <https://github.com/exhuma/turnstile>`_ provides the OIDC
   flow, sessions, cookies, the CSRF check, agent tokens and their
   database tables.
   Adriano keeps what a user may do: roles, namespaces, reviewers.
   CI push tokens stay a separate scheme (:doc:`0012-push-tokens`).
#. **No start without a provider.**
   The web refuses to start when a sign-in setting is missing and
   names it.
   The state "nobody can sign in" no longer exists.
#. **Agents read, people decide.**
   A token reads what its owner may read.
   Recording a decision and starting a poll need a person.
#. **A user is one id.**
   The library makes it up when somebody comes for the first time.
   Decision events store it with the name and email address of that
   moment, instead of the provider's issuer and subject.
   Reviewers are named by role only.
#. **Development uses a real provider.**
   ``task dev`` and ``task demo`` start Dex with four test users, from
   files in ``deploy/demo`` that production never reads.
#. **A new database schema.**
   One baseline migration replaces the earlier ones.
   A database of an earlier release is refused.

Alternatives considered
-----------------------

* Keep the development sign-in as a mode of the library.
  A bypass that exists can be switched on.
* mock-oauth2-server as the provider for development.
  It lets everybody type their own claims, so it has no users with
  fixed roles.
* Keycloak for development.
  It does everything, but it needs far more memory and time to start,
  and a realm export instead of one short file.

Consequences
------------

* A fix in the sign-in is a new version of the library.
* Adriano contains no code that lets somebody in without a provider.
* The user id is Adriano's own, so a backup of the database must
  include the table ``turnstile_account``: without it, everybody is a
  new user.
* Sign-in always verifies TLS certificates.
  An internal certificate authority needs
  ``ADRIANO_EXTRA_CA_CERTS``.
* Development and the demo need one more container and a free port,
  5556.
* The demo's provider shares the network of the Adriano container, so
  that the browser and Adriano reach it at the same address.
