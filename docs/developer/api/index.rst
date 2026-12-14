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

.. toctree::
   :maxdepth: 1

   app
   app.catalog_config
   app.clock
   app.config_access
   app.composition
   app.config_namespaces
   app.config_policies
   app.config
   app.database
   app.errors
   app.http_headers
   app.main
   app.nul_bytes
   app.runner_composition
   app.source_config
   app.tls
   app.validation_messages
   app.web

Authentication
--------------

The Backend-for-Frontend sign-in (confidential OIDC client, session
cookies, CSRF), token validation, the dev login, push tokens and the
per-namespace access rules.

.. toctree::
   :maxdepth: 1

   app.auth
   app.auth.access
   app.auth.cipher
   app.auth.claims
   app.auth.cookies
   app.auth.csrf
   app.auth.deps
   app.auth.dev
   app.auth.idp
   app.auth.oidc
   app.auth.pages
   app.auth.push
   app.auth.status

Command line
------------

The ``adriano`` console script, one module per command.

.. toctree::
   :maxdepth: 1

   app.cli
   app.cli.check_config
   app.cli.common
   app.cli.migrate
   app.cli.poll
   app.cli.runner
   app.cli.seed_synthetic
   app.cli.serve

Domain
------

The pure domain core: record parsing, validation, hashing and the
approval rules. It does no I/O.

.. toctree::
   :maxdepth: 1

   app.domain
   app.domain.approval
   app.domain.errata
   app.domain.fields
   app.domain.frontmatter
   app.domain.hashing
   app.domain.identity
   app.domain.issues
   app.domain.records
   app.domain.relationships
   app.domain.titles
   app.domain.validation
   app.domain.validation_errata
   app.domain.values
   app.domain.visibility

Routers
-------

The HTTP layer. Each module owns one group of routes and delegates
to services.

.. toctree::
   :maxdepth: 1

   app.routers
   app.routers.auth
   app.routers.auth_dev
   app.routers.candidates
   app.routers.decisions
   app.routers.facets
   app.routers.health
   app.routers.me
   app.routers.not_indexed
   app.routers.poll_jobs
   app.routers.records
   app.routers.request_params
   app.routers.sources

Schemas
-------

Pydantic request and response models of the HTTP API.

.. toctree::
   :maxdepth: 1

   app.schemas
   app.schemas.approval
   app.schemas.auth
   app.schemas.not_indexed
   app.schemas.poll_jobs
   app.schemas.records
   app.schemas.sources

Services
--------

Business orchestration over the domain, the source ports and the
storage port.

.. toctree::
   :maxdepth: 1

   app.services
   app.services.approval_summary
   app.services.approval_view
   app.services.auth_sessions
   app.services.decisions
   app.services.dev_roles
   app.services.diff
   app.services.errata_view
   app.services.ingest
   app.services.ingest_jobs
   app.services.ingest_runner
   app.services.intake
   app.services.intake_checks
   app.services.intake_queue
   app.services.not_indexed_view
   app.services.oidc_login
   app.services.poll_apply
   app.services.poll_collect
   app.services.poll_jobs
   app.services.poll_plan
   app.services.polling
   app.services.record_detail
   app.services.record_lookup
   app.services.record_relationships
   app.services.record_siblings
   app.services.registrations
   app.services.runner_heartbeat
   app.services.runner_schedule
   app.services.runner_status
   app.services.search
   app.services.session_values
   app.services.seed_synthetic
   app.services.seed_synthetic_errata
   app.services.seed_synthetic_gen
   app.services.seed_synthetic_text
   app.services.sources_view

Sources
-------

The provider-neutral source port and its filesystem and GitLab
adapters.

.. toctree::
   :maxdepth: 1

   app.sources
   app.sources.filesystem
   app.sources.gitlab
   app.sources.gitlab_api
   app.sources.gitlab_settings
   app.sources.port
   app.sources.registry

Storage
-------

The storage port and its PostgreSQL implementation.

.. toctree::
   :maxdepth: 1

   app.storage
   app.storage.approval_values
   app.storage.errata_values
   app.storage.intake_values
   app.storage.job_values
   app.storage.port
   app.storage.port_approval
   app.storage.port_jobs
   app.storage.port_queue
   app.storage.port_records
   app.storage.port_search
   app.storage.port_sources
   app.storage.postgres.queue
   app.storage.queue_values
   app.storage.search_values
   app.storage.session_port
   app.storage.postgres
   app.storage.postgres.approval_sql
   app.storage.postgres.convert
   app.storage.postgres.errata
   app.storage.postgres.events
   app.storage.postgres.migrations
   app.storage.postgres.models
   app.storage.postgres.poll_jobs
   app.storage.postgres.record_listings
   app.storage.postgres.record_sync
   app.storage.postgres.records
   app.storage.postgres.registrations
   app.storage.postgres.runner_lease
   app.storage.postgres.runners
   app.storage.postgres.search
   app.storage.postgres.sessions
   app.storage.postgres.store
   app.storage.postgres.store_jobs
   app.storage.postgres.visibility_sql
   app.storage.values

