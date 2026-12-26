Python API reference
====================

Reference for the backend package ``app``, generated from the
docstrings.
There is one page per module.
Narrative pages link here with ``:mod:`` rather than repeating what the
docstrings say.

Top-level modules
-----------------

Application wiring, configuration and cross-cutting helpers.
Everything that is not part of a package below lives here.

.. include:: ../../_generated/api/top-level.inc

Authentication
--------------

The Backend-for-Frontend sign-in (confidential OIDC client, session
cookies, CSRF), token validation, the dev login, push tokens and the
per-namespace access rules.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.auth
   /_generated/api/app.auth.*

Command line
------------

The ``adriano`` console script, one module per command.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.cli
   /_generated/api/app.cli.*

Domain
------

The pure domain core: record parsing, validation, hashing and the
approval rules. It does no I/O.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.domain
   /_generated/api/app.domain.*

Routers
-------

The HTTP layer. Each module owns one group of routes and delegates
to services.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.routers
   /_generated/api/app.routers.*

Schemas
-------

Pydantic request and response models of the HTTP API.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.schemas
   /_generated/api/app.schemas.*

Services
--------

Business orchestration over the domain, the source ports and the
storage port.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.services
   /_generated/api/app.services.*

Sources
-------

The provider-neutral source port and its filesystem and GitLab
adapters.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.sources
   /_generated/api/app.sources.*

Storage
-------

The storage port and its PostgreSQL implementation.

.. toctree::
   :maxdepth: 1
   :glob:

   /_generated/api/app.storage
   /_generated/api/app.storage.*
