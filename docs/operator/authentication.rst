Authentication and access
=========================

Adriano has no user accounts of its own.
People sign in at your OIDC identity provider.
Adriano itself is the OIDC client: it signs the user in, keeps the
provider's tokens on the server, and gives the browser only a session
cookie.
The user's roles come from the access token.
Signed-out visitors can read the spaces that are public, and
nothing else (:ref:`signed-out-visitors`).
Agents read with a token that belongs to a user (:ref:`agents`).
CI jobs use separate *push tokens* that can only submit candidates.

How sign-in works
-----------------

.. md-mermaid::

   sequenceDiagram
     actor User
     participant UI as Browser
     participant API as Adriano
     participant IdP as OIDC provider

     User->>UI: opens Adriano, clicks Sign in
     UI->>API: GET /auth/login
     API-->>UI: redirect to the provider
     User->>IdP: signs in
     IdP->>UI: redirect to /auth/callback
     UI->>API: GET /auth/callback
     API->>IdP: exchange code (client secret)
     IdP-->>API: ID, access and refresh tokens
     API->>API: validate tokens,<br/>store encrypted session
     API-->>UI: session cookie
     UI->>API: requests with the cookie
     API->>API: look up the permissions<br/>in each space
     API-->>UI: data, or 401 / 403

The browser never sees a token.
It holds one cookie, ``__Host-adriano-session``, that is only sent to
Adriano's own address (``Secure``, ``HttpOnly``, ``SameSite=Strict``).
The tokens stay in the database, encrypted with
:envvar:`ADRIANO_ENCRYPTION_KEY`.
Adriano contacts the provider when a user signs in, to renew an
expiring access token, and when a user signs out.
It reads the provider's discovery document the first time it needs it,
not at start-up, so an unreachable provider never stops Adriano.
While the provider is unreachable, nobody can sign in.
Sessions keep working until their access token expires; after that
requests answer HTTP 503 (``unavailable``) until the provider is back,
and nobody is signed out.
Signed-out visitors notice nothing.

Session lifetime
----------------

A reload or a new tab keeps the user signed in.
A session ends when one of these happens:

* The user is inactive for :envvar:`ADRIANO_SESSION_IDLE_MINUTES`
  (default 8 hours).
* :envvar:`ADRIANO_SESSION_MAX_HOURS` (default 24 hours) passed since
  sign-in, however active the user is.
* The provider refuses to renew the access token, for example because
  the user was disabled or the provider session ended.
* The user signs out.
  Adriano deletes the session, revokes the refresh token and also ends
  the user's session at the provider.

In every case the user's next request answers 401, and the web UI
sends them to sign in again.
Changing :envvar:`ADRIANO_ENCRYPTION_KEY`, or deleting the rows of
``turnstile_browser_session``, signs everyone out.
Every sign-in deletes the sessions that have expired.
Sessions live in PostgreSQL, so every replica sees them
(:doc:`scaling`).

Identity provider contract
--------------------------

Register one **confidential client** for Adriano
(authorization code flow with PKCE, client authentication on with
a client secret) and configure:

Redirect URI
   ``https://<your Adriano address>/auth/callback``.
Post-logout redirect URI
   ``https://<your Adriano address>/``.
Refresh tokens
   Enable the ``offline_access`` scope (it is part of the default
   :envvar:`ADRIANO_OIDC_SCOPE`).
   The provider should rotate refresh tokens and bound their
   lifetime; Adriano stores the newest one.
Access token audience
   Access tokens must be JWTs and contain
   :envvar:`ADRIANO_OIDC_AUDIENCE`.
   Many providers need an explicit audience mapper for this.
Access token roles
   A list of role names at the path named by
   :envvar:`ADRIANO_OIDC_ROLES_CLAIM` (default ``roles``;
   ``realm_access.roles`` for Keycloak realm roles).
Signing algorithm
   RS256 or ES256. Tokens signed any other way are refused.
Web origins
   Not needed.
   The browser never calls the provider from JavaScript.

Adriano recognises a user by :envvar:`ADRIANO_OIDC_ISSUER` together
with the ``sub`` claim of their token, and gives them an id of its own
that it stores with their decisions.
If the provider moves to another address, everybody is a new user,
unless you change the column ``issuer`` of the table
``turnstile_account`` at the same time.

Adriano builds both URIs from the address the browser used: the
request's scheme and ``Host`` header.
Behind a TLS-terminating proxy, the proxy must pass ``Host`` through
unchanged and :envvar:`ADRIANO_FORWARDED_ALLOW_IPS` must trust it, or
the redirect URI will not match the registered one
(:doc:`troubleshooting`).
Production needs HTTPS; the cookie is refused over plain HTTP, except
on ``http://localhost`` for development.

Keycloak
^^^^^^^^

#. Create a client with **Client authentication** on and the
   **Standard flow** enabled.
#. Set the valid redirect URI and the valid post-logout redirect URI
   as above.
#. Under **Credentials**, copy the client secret into
   :envvar:`ADRIANO_OIDC_CLIENT_SECRET`.
#. In the realm settings (**Tokens**), turn on **Revoke Refresh
   Token**, so that refresh tokens rotate.
#. In the realm settings (**Sessions**), set the **SSO Session Idle**
   and **SSO Session Max** to values at least as long as you want
   Adriano sessions to last; Adriano never outlives them.
#. Add the audience mapper and the roles claim as described above.

Then set (in ``.env`` with Compose, in the ConfigMap and the Secret
on Kubernetes):

.. code-block:: sh

   ADRIANO_OIDC_ISSUER=https://idp.example.com/realms/adr
   ADRIANO_OIDC_CLIENT_ID=adriano
   ADRIANO_OIDC_CLIENT_SECRET=<client secret>
   ADRIANO_ENCRYPTION_KEY=<encryption key>
   ADRIANO_OIDC_AUDIENCE=adr_viewer
   ADRIANO_OIDC_ROLES_CLAIM=realm_access.roles

Generate the encryption key once and keep it secret:

.. code-block:: sh

   openssl rand -base64 32 | tr '+/' '-_'

All settings are described in :doc:`configuration`.

.. _who-may-sign-in:

Who may sign in
---------------

.. warning::

   By default, **everybody who has an account at the identity provider
   can sign in**, create spaces and read the spaces that are open to
   everybody who is signed in.
   This includes strangers if people can create their own account
   there, or sign in with an account of another provider, for example
   Google.
   In Keycloak, look at **Realm settings** (**Login**, **User
   registration**) and at **Identity providers**.

:envvar:`ADRIANO_OIDC_SIGN_IN_ROLES` lets only people with one of these
roles in:

.. code-block:: sh

   ADRIANO_OIDC_SIGN_IN_ROLES=adr-user

#. Create the role at the provider and give it to the people who may use
   Adriano, and to service accounts that read with an access token.
   Do this before you change the setting: it locks everybody else out.
#. Do not use a role that new accounts get by themselves.
   In Keycloak, these are the roles in **Realm settings** (**User
   registration**, **Default roles**), and ``default-roles-<realm>``
   itself.
   **Default groups** on the same page and the **Mappers** of an identity
   provider can give roles to new accounts as well.
#. Set the variable and restart Adriano.

*Check:* somebody without the role gets an error page after the sign-in,
and the log has ``Sign-in failed`` with the reason ``no required role``.

Administrators always get in.
When somebody loses the role, Adriano notices it as soon as it gets a new
token of this person from the provider, usually within minutes while they
use Adriano.
Their agent tokens stop then, too.
While the person does not use Adriano, the agent tokens go on working for
up to 30 days: delete them, as described in :ref:`somebody-leaves`.
Public spaces stay readable for signed-out visitors.

.. _signed-out-visitors:

Signed-out visitors
-------------------

A browser without a session cookie is not turned away, as long as
one space is public (:ref:`space-permissions`).
Its ``GET`` and ``HEAD`` requests are *anonymous*: they read the
public spaces at the published level, and nothing else.
Every other request without a session answers 401
``unauthorized``.

These routes answer anonymous callers, at the published level:

- the record search and its filters;
- a record, with its links and approval outcome;
- ``/api/v1/me``, which says ``signed_in: false`` and lists the public
  spaces;
- ``/healthz``, ``/openapi.json``, ``/api/docs`` and the sign-in flow
  under ``/auth/``.

These routes need a session, and answer an anonymous caller with 401
before anything else:

- the Sources page and everything that manages a space;
- the Not indexed list and its entries;
- recording a decision.

Comparing two revisions of a record needs ``read`` on its space:
an anonymous caller gets 401 and a signed-in user without ``read``
gets 403, so a public space shows no diff to its visitors.

Push intake needs neither: it takes only a push token (see
:doc:`ci-push`).

When no space is public, an anonymous caller sees nothing: the
record search, its filters and the record routes answer 401 as for any
signed-out request, ``/api/v1/me`` lists no space, and the web UI
shows the sign-in screen.
A signed-in user who can see no space at all gets 403
``permission_required``.
A record in a space the caller cannot see answers the same 404
as a record that does not exist; for a signed-out visitor the answer
carries the hint "sign in to see more", whichever the case.
Neither answer tells a visitor whether a hidden space exists.

Signed-out visitors can learn the short name, name and description of
each public space, and nothing about the others.

.. _space-permissions:

Who may do what
---------------

People manage access in the web UI, for each space on its own
(:doc:`/user/spaces`, :doc:`/user/people`).
Everybody who is signed in may create a space, unless
:envvar:`ADRIANO_SPACE_CREATOR_ROLES` limits it, up to the number in
:envvar:`ADRIANO_SPACES_PER_PERSON`.
Who creates a space holds every permission in it.

A person gets into a space as a member, through an invitation link, or
through a role of the identity provider that the space links to
permissions.
These are the permissions:

``read``
   Browse and search the records, candidates and Not indexed entries
   of the space, and see its sources.
``review``
   Accept or reject records.
   Includes ``read``.
``manage``
   Change the space and its settings, its members, invitations,
   sources, runners and push tokens; start a sync; see why a sync
   failed.
   Linking a role also needs the role of an administrator, because it
   lets people in without asking them.
   Includes ``read``, but not ``review``.

Each space also says who else may read it.
A manager can always choose ``members``.
The other two need a manager who is an administrator as well, because
the records then appear in the search of people who are not in the space:

``members``
   Nobody else (the default).
``signed_in``
   Everybody who is signed in reads all of it.
``public``
   Everybody, signed in or not, reads the published records and their
   approval outcomes, and nothing else.

For everybody else, the space, its records, candidates, decisions and
Not indexed entries do not exist: every address answers 404, as for
something that does not exist.

The managers decide as well whether records need approval (they do by
default) and whether authors may approve their own work (they may not
by default).
Adriano knows an author only from a pushed candidate that names one; it
refuses nobody a verdict on a record that a runner read.

Administrators
^^^^^^^^^^^^^^

The holders of :envvar:`ADRIANO_OIDC_ADMIN_ROLES` manage the shared
runners and can appoint a manager for a space, both on the page
**Admin** (:doc:`/user/admin-page`).
They link roles to the spaces that they manage, open these spaces to
others, and may create any number of spaces.
They don't read a space unless it gives them a permission, too.
Every manager sees an appointed manager in the list of members.

.. _agents:

Agents
------

An agent, such as a coding assistant or a script, sends
``Authorization: Bearer <token>`` with every request to the API.
It acts for the user the token belongs to and reads what that user may
read.
It can never record a decision or manage anything; these
answer 403 ``forbidden``.
Two kinds of token work:

An agent token
   A signed-in user creates it for one agent with
   ``POST /auth/tokens`` (:doc:`/developer/http-api`); the web UI has
   no page for it.
   It has the roles its owner had when they last used Adriano, and it
   stops working when that was more than 30 days ago, until they sign
   in again.
An access token of the identity provider
   It needs the audience in :envvar:`ADRIANO_OIDC_AUDIENCE`.

.. _somebody-leaves:

When somebody leaves
--------------------

#. Lock their account at the provider.
#. Delete their agent tokens as a user with one of the
   :envvar:`ADRIANO_OIDC_ADMIN_ROLES`.
   The tokens would otherwise work until those 30 days are over.
#. In each space where they were a manager, let another manager remove
   them, and delete the runners and push tokens that they may know.
   These tokens belong to the space or the source, not to a person, so
   they work until somebody deletes them.

Push tokens for CI
------------------

Push tokens are secrets that belong to one source.
A push token:

- lets a CI job submit candidates for that one source, which puts them
  in the space of the source;
- grants no read access and works on no other request;
- is never accepted for sign-in, and a session is never accepted
  for pushes.

See :doc:`ci-push` to create, hand out and rotate them.

What the API answers
--------------------

``401`` with ``unauthorized``
   Either the request carried no session cookie and no token and asked
   for something a signed-out visitor may not have: anything but a
   read of a public space, or any read when no space is public.
   A comparison of revisions carries a detail that says to sign in to
   compare.
   Or its cookie or token is not valid (any more): the session ended,
   or the token is unknown, expired or meant for another audience.
   The user signs in again.
``403`` with ``cross_site``
   A state-changing request lacked the header
   ``X-CSRF-Protection: 1`` or came from another origin
   (:doc:`troubleshooting`).
   Adriano checks this before the session, so a request with an
   unknown cookie and no header answers 403, not 401.
``403`` with ``forbidden``
   An agent asked for something that only a person may do, or a member
   of a space for something that needs another permission.
   Or the user has none of the roles in
   :envvar:`ADRIANO_OIDC_SIGN_IN_ROLES`.
``403`` with ``permission_required``
   The user is signed in, but can read no space at all, or lacks the
   permission to decide.
   A record, source or Not indexed entry in a space the user
   cannot read answers ``404`` instead.
``422`` with ``invalid_parameter``
   The path or a query parameter contains a NUL character, which the
   database cannot store.
``503`` with ``unavailable``
   The identity provider (or its signing keys) cannot be reached.

The health endpoint and the API reference page (``/api/docs``) need
no sign-in; they contain no records and no secrets.

Caching and reverse proxies
^^^^^^^^^^^^^^^^^^^^^^^^^^^

What the API answers depends on the session cookie or token: one address shows
a signed-out visitor the public spaces and a signed-in user
everything they may read.
Adriano therefore sends ``Cache-Control: no-store`` and
``Vary: Cookie, Authorization`` on every response under ``/api/`` and
``/auth/``, errors included.
Leave them alone:

- A caching reverse proxy or CDN must honour them, and must not be
  configured to cache ``/api/`` or ``/auth/`` regardless of
  ``Cache-Control`` (nginx ``proxy_ignore_headers Cache-Control``,
  Varnish ``beresp.ttl`` overrides and similar).
  One caller would otherwise get another's answer.
- Do not strip the ``Cookie`` or ``Authorization`` header from
  requests to ``/api/``, and do not add ``Cache-Control`` for them.
- The web UI's own files, ``/config.js`` and ``/healthz`` keep their
  own headers and may be cached.
