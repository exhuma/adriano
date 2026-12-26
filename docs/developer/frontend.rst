Frontend
========

The frontend is a Vue 3 single-page application built with Vite,
TypeScript and Vuetify 4.
It lives in ``frontend/`` and talks to the backend only through the
HTTP API (:doc:`http-api`).
Business rules stay in the backend; the frontend does presentation and
user-experience checks only.

Structure
---------

Everything below is under ``frontend/src``.

``views/``
   One component per route: ``SearchView`` (the landing page, with
   search terms and filters kept in the query string so a result list
   is shareable by URL), ``RecordView``, ``SourcesView``,
   ``AuthCallbackView`` and ``NotFoundView``.
   Routes are declared in ``router/index.ts`` and load lazily:

   ``/``
      Search.
   ``/ns/:ns/records/:uuid``
      A record or erratum page; ``:ns`` is the namespace id.
   ``/ns/:ns/records/:uuid/candidates/:ref``
      A candidate of that record; ``:ref`` may contain slashes.
   ``/sources``
      Registration status.
   ``/not-indexed`` and ``/not-indexed/entry``
      Documents that cannot be indexed.

   An ADR is addressed by its namespace and UUID everywhere, in links,
   in the URL and in the API calls; ``utils/recordPaths.ts`` builds the
   paths.

``components/``
   Reusable pieces.
   The ``record/`` and ``search/`` subfolders hold the parts of the
   record page and the search page.

   Unstyled components shared with other applications come from the
   git submodule ``frontend/vendor/vue-trellis`` and are imported
   through ``@trellis``: ``MainNav`` gives its ``OverflowNav`` the
   Vuetify look.
   Change them in `their own repository
   <https://github.com/exhuma/vue-trellis>`_, then update the
   submodule.

``composables/``
   Stateful logic shared by components, for example ``useAuth``,
   ``useSearchQuery``, ``useRecordDetailView`` and
   ``useThemePreference``.

``api/``
   The HTTP client and one module per resource.

``types/``
   TypeScript types.
   ``openapi.ts`` is generated; see below.

``utils/``
   Pure helpers.
   ``utils/labels/`` maps backend enum values to an icon and text
   pair, so a status is never conveyed by colour alone.

``auth/``
   OIDC set-up, the dev sign-in and the re-authentication guard.

``plugins/vuetify.ts``
   The Vuetify instance: theme, global defaults and aliases.

``config.ts``
   The typed runtime configuration.

API client and generated types
------------------------------

Every request goes through the client in ``api/index.ts``, which
sends the session cookie and CSRF header, shapes errors into ``ApiError`` and routes
401 responses to the re-authentication guard.
Components never call ``fetch`` directly.

``src/types/openapi.ts`` is generated from the backend's OpenAPI
document and must not be edited by hand.
Regenerate it after changing a backend route or schema:

.. code-block:: sh

   cd frontend
   npm run gen:types

``scripts/gen-types.mjs`` fetches ``/openapi.json`` from the running
dev backend (``OPENAPI_URL``, default http://localhost:8100) and
refreshes the committed snapshot ``frontend/openapi.json``.
When the backend is not running it falls back to that snapshot.
Commit the snapshot and the generated types together.

The served schema contains the ``/auth/dev/*`` routes only when the
backend runs with dev auth enabled: ``ADRIANO_DEV_AUTH_ENABLED=true``,
``ADRIANO_DEV_SHARED_SECRET`` set and ``ADRIANO_SESSION_KEY`` set to a
valid Fernet key (the application refuses to start with dev auth and
without the key).
The committed snapshot contains these routes, so generate it from a
backend started like this, or the types lose them:

.. code-block:: sh

   cd backend
   export ADRIANO_DEV_AUTH_ENABLED=true
   export ADRIANO_DEV_SHARED_SECRET="$(openssl rand -hex 32)"
   export ADRIANO_SESSION_KEY="$(uv run python -c \
     'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
   export ADRIANO_CONFIG_FILE="$PWD/../catalog.demo.yaml"
   uv run uvicorn app.main:app --port 8100

Run ``npm run gen:types`` in ``frontend/`` while it is running.
``task dev:backend`` serves the same schema when the ``.env`` file
sets the three variables (:doc:`getting-started`).
The hand-written modules in ``types/`` re-export or narrow the
generated types.

Namespaces and permissions
--------------------------

``useMe`` holds the caller's ``GET /api/v1/me`` answer: the
namespaces the caller has a grant on and the public ones, with
the caller's permissions and reviewer eligibility there.
A public namespace without a grant has ``public: true`` and no
permissions; a signed-out visitor gets only those (``signed_in`` is
false and the identity fields are ``null``).
Components ask ``can(permission, namespace)`` for an object of one
namespace (for example the "Poll now" button of a registration) and
``canAnywhere(permission)`` for page-level controls (for example
"Poll all").
Two lists answer "which namespaces":
``visibleNamespaces()`` holds the namespaces the caller can read and
the public ones, and feeds the search filter; ``readableNamespaces()``
holds only those the caller can read in full, and feeds the Not
indexed filter, whose entries are never public.
``namespaceTitle(id)`` names every namespace.
Each page shows its filter when its list holds more than one
namespace.
The search filter marks a public namespace the caller cannot read
with the subtitle "Public" in its options (the ``props.subtitle`` of
the option), since only its published records can match.
The search filter adds the facet count to the options the facets list;
the facets never decide which options or titles appear.
These checks only decide what to show; the backend enforces access
(:doc:`security`).

Links into a namespace the caller cannot read arrive as
``restricted`` placeholders without a title.
An outbound placeholder carries the UUID the visible document already
names; an inbound one has no UUID.
The record page shows them as a lock icon and the namespace id, never
as a link; where the API withholds the id (the caller sees the
record's namespace only at the published level), the text says
"another namespace".
The Sources page shows problem details only for registrations of
namespaces the caller operates, and otherwise the text "Problem
details are shown to operators of this namespace."

"Poll now" and "Poll all" request poll jobs (``usePollJobs``): the
request answers 202 and the page follows the job, with a growing delay
between reads, until it is ``done`` or ``failed``.
``GET /api/v1/sources/runners`` feeds one chip per namespace with a
pollable source (``RunnerStatus``) and the warning that a pending
poll waits for a runner that is not checked in.

State management
----------------

There is no Pinia.
Shared state lives in module-level singletons exposed by composables
(``useAuth``, ``useThemePreference`` and others) as read-only refs.
Anything stored in the browser is a convenience only: every access to
``localStorage`` is wrapped in ``try``/``catch`` so that a blocked
store never breaks the application.

Authentication flow
-------------------

``main.ts`` calls ``initAuth()`` from ``composables/useAuth.ts``
before anything can issue a request.
It restores the session with ``GET /auth/session`` and wires the API
client's 401 handler.

Signed-out visitors
   After the session check, a visitor without a session loads
   ``GET /api/v1/me`` anonymously.
   When it lists at least one namespace (the public ones), the app
   shows the catalog, the search and record pages, with a Sign in
   button (``SignInButtons``) in the app bar where the user menu is
   for signed-in users; below ``md`` the collapsed menu holds the
   same entries.
   The navigation lists only Catalog: there is no link to Sources or
   Not indexed, and no configuration-problem chip, since that links to
   Sources.
   When ``/me`` lists no namespace, ``SignInScreen`` is shown.
   Sign-in works as for the sign-in screen: OIDC through
   ``/auth/login?return_to=<path>``, and the dev sign-in dialog where
   the build allows it (``useAuth().openDevLogin``).
   A record page at the published level shows "Sign in to compare
   revisions" instead of the diff, and a Sign in button next to the
   note that reviewer names and comments are only shown to readers.

Session
   The backend is the OIDC client; the SPA holds no tokens, only an
   HttpOnly cookie it cannot read.
   While the session is being restored the app shows a neutral
   loading state, so a reload keeps the user signed in.
   Sign-in navigates to ``/auth/login?return_to=<path>``; sign-out
   posts to ``/auth/logout`` and follows the returned
   ``end_session_url``.
   The API client sends same-origin credentials and the
   ``X-Adriano-CSRF: 1`` header on unsafe methods.

Dev sign-in (``auth/devAuth.ts``, ``auth/devPresets.ts``)
   Reached only through the dynamically imported ``DevLoginDialog``,
   which is gated by a build-time literal (``import.meta.env.DEV``
   and ``VITE_DEV_AUTH``).
   In a production build the bundler removes the dialog and
   everything only it imports.
   ``npm run build`` verifies this with
   ``scripts/check-no-dev-auth.sh``, which fails the build when
   dev-login markers appear in ``dist/``.

Pages that need a session (``meta.requiresSession``)
   The routes Sources, Not indexed and a Not indexed entry carry
   ``meta: { requiresSession: true }``: they show internal state that
   is never public.
   The app shell does not mount them for a signed-out visitor but
   shows ``SignInScreen`` with a sentence on why, and the sign-in
   returns to the URL that was asked for (``return_to`` is the current
   path and query).
   A new page that shows source configuration, errors or other
   internal state needs the flag too.

Re-authentication guard (``auth/reauthGuard.ts``)
   A 401 only means "the session ended" when the app believed the user
   was signed in.
   ``useAuth`` knows this from the startup check (or a dev login) and
   passes it to the guard; for a visitor without a session the guard
   ignores the 401: it never redirects, never counts an attempt and
   never shows the blocking error, so it cannot loop.
   The view that made the request shows the server's ``detail``
   instead (for example the diff's "sign in to compare").
   For a signed-in user a 401 normally means the session ended and
   one redirect to sign-in fixes it.
   A session can also be valid yet rejected by the backend, for example
   because of the token's audience, and redirecting again would loop.
   The guard allows one redirect per failure episode, counted in
   ``sessionStorage``, and then shows a blocking error instead.

Runtime configuration
---------------------

One built image must run in any environment, so deployment settings
are not baked into the bundle.
``config.ts`` is the only module that reads ``window.__APP_CONFIG__``
or ``import.meta.env``; components import named values from it.

In the container, the backend (``app/web.py``) renders ``/config.js``
from its ``ADRIANO_*`` settings, and ``index.html`` loads it before the
bundle.
The file carries only ``apiBaseUrl`` and ``oidcEnabled``; the
OIDC client settings stay on the server.
Operators find the consequences in :doc:`/operator/index`.

In development, ``public/config.js`` is an empty stub, and
``config.ts`` falls back to ``VITE_*`` variables such as
``VITE_API_BASE_URL``.
The Vite dev server proxies ``/api``, ``/healthz`` and ``/auth/dev``
to the backend (``VITE_DEV_PROXY_TARGET``, default
http://localhost:8100).

The dev-login switch ``VITE_DEV_AUTH`` is deliberately not part of the
runtime configuration.
It is a build-time literal, so no container setting can turn dev login
on in a deployed image.
Never add it to the rendered ``config.js``.

UI route and Vuetify first
--------------------------

The frontend uses Vuetify rather than a hand-built component set with
plain CSS.
The catalog needs data-table-like lists and filters, and Material
Design is an acceptable look for an internal governance tool, so
ready-made components outweigh hand-written ARIA primitives.

Vuetify first
^^^^^^^^^^^^^

Before writing custom CSS, use Vuetify's own mechanisms, in this
order, and stop at the first one that can express the change:

1. **Theme** in ``plugins/vuetify.ts``: colours, theme variables such
   as ``border-opacity`` and the emphasis opacities, and the theme
   selection.
2. **Global defaults** in ``createVuetify({ defaults })``:
   per-component prop defaults, component aliases and nested
   defaults.
3. **Scoped defaults** with ``<v-defaults-provider>`` for one region.
4. **Component props and utility classes** for spacing, flex,
   typography, position and visibility (``d-sr-only``), plus layout
   components such as ``v-container``.
5. **Vuetify SASS settings** through the ``styles.configFile`` option
   of ``vite-plugin-vuetify``, only for values Vuetify exposes as SASS
   variables and steps 1 to 4 cannot reach.
6. **Custom scoped CSS** as a last resort.
   It may use theme variables only, such as
   ``rgb(var(--v-theme-primary))``, and each rule needs a comment
   saying why steps 1 to 5 could not express it.

Related rules:

- No hex, ``rgb`` or named colours outside ``plugins/vuetify.ts``.
- No global stylesheet or design-token file outside the Vuetify theme.
- Set a prop at the call site only when that instance has to differ
  from the global default.

``tests/style-blocks.test.ts`` enforces the colour and comment rules
for every ``<style>`` block.

Theming and dark mode
^^^^^^^^^^^^^^^^^^^^^

``plugins/vuetify.ts`` defines a ``light`` and a ``dark`` theme and
sets ``defaultTheme: "system"``, which follows the operating system.
``useThemePreference`` lets a user choose light, dark or system through
the user menu, applies the choice with ``useTheme().change()`` and
remembers it in ``localStorage``.

Status colours double as text colours on a tonal tint, so they are
darkened in the light theme until they reach a contrast ratio of at
least 4.5:1 on both the surface and the 12% tint.
``tests/plugins/vuetify.test.ts`` checks every pair in both themes;
when you change a theme colour, run it.

Global defaults give the app one look: flat bordered cards, small
tonal chips, text fields with ``hideDetails: "auto"`` and a single
page width through ``VContainer.maxWidth``.

Accessibility conventions
^^^^^^^^^^^^^^^^^^^^^^^^^

- Never convey meaning by colour alone.
  Status chips carry an icon and text from ``utils/labels/``; when the
  text is hidden at small widths, an ``aria-label`` and screen-reader
  text keep it.
- A "Skip to main content" link is the first focusable element.
- Dynamic updates such as copy confirmations, diff summaries and the
  health indicator are announced through ``role="status"`` with
  ``aria-live="polite"``.
- Hide text visually with ``d-sr-only``, not with custom CSS.
- Tables get a caption, and card titles are real headings.
- Use Vuetify's focus styles; only add a theme-variable rule where a
  control lacks a visible focus ring.
- Write error and recovery messages for people: say what happened and
  what to do next.
