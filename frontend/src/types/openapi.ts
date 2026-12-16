/**
 * Generated from the backend OpenAPI schema. Do not hand-edit.
 * Regenerate with `npm run gen:types` (see scripts/gen-types.mjs).
 */

export type JsonValue = string | number | boolean | JsonValue[] | {
            [key: string]: JsonValue;
        } | null;

export interface paths {
    "/healthz": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Healthz
         * @description Report application, database and configuration health.
         *
         *     Returns HTTP 200 with ``status: ok`` when the database is
         *     reachable, or HTTP 503 with ``status: degraded`` otherwise. The
         *     ``config``, ``namespaces``, ``policies`` and ``registrations`` keys
         *     report the configuration loaded at startup; ``runners`` the
         *     namespaces' ingest runners, read only while the database is
         *     reachable.
         *
         *     :param response: Outgoing response, used to set the status code.
         *     :param db: Request-scoped database session.
         *     :param runtime: Startup state of the catalog.
         *     :param settings: Application settings (auth status).
         *     :param provider: Storage provider (runner rows).
         *     :returns: A mapping with ``status``, ``database``, ``config``,
         *         ``namespaces``, ``policies``, ``registrations``, ``runners``,
         *         ``auth`` and ``version`` keys.
         */
        get: operations["healthz_healthz_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Login
         * @description Start an OIDC sign-in.
         *
         *     :param request: The request (its origin builds the redirect URI).
         *     :param return_to: Relative path to continue at after sign-in.
         *     :param service: The sign-in flow.
         *     :returns: A 302 to the IdP that sets the sign-in binding cookie.
         */
        get: operations["login_auth_login_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/callback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Callback
         * @description Complete an OIDC sign-in.
         *
         *     :param request: The request (sign-in binding cookie).
         *     :param code: Authorization code.
         *     :param state: Sign-in state.
         *     :param error: Error code of a refused authorization.
         *     :param service: The sign-in flow.
         *     :returns: The landing page with the session cookie, or the error
         *         page (status 400).
         */
        get: operations["callback_auth_callback_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/landing.js": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Landing Script
         * @description Serve the landing page's script.
         *
         *     :returns: The script (``no-store`` like every ``/auth`` answer, see
         *         :mod:`app.http_headers`).
         */
        get: operations["landing_script_auth_landing_js_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Session Status
         * @description Tell the SPA whether it has a usable session.
         *
         *     :param request: The request (session cookie).
         *     :param sessions: The session service.
         *     :returns: The session state.
         */
        get: operations["session_status_auth_session_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Logout
         * @description Sign out.
         *
         *     :param request: The request (session cookie, origin).
         *     :param response: The response (clears the cookie).
         *     :param sessions: The session service.
         *     :param idp: The OIDC client, if configured.
         *     :returns: The IdP's end-session URL, or ``null``.
         */
        post: operations["logout_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Me
         * @description Describe the caller.
         *
         *     :param caller: The caller, signed in or anonymous, and their access.
         *     :param runtime: Startup state (namespaces, grants and policies).
         *     :returns: Identity, and per listed namespace the permissions,
         *         whether it is public and reviewer eligibility.
         */
        get: operations["get_me_api_v1_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/records": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Records
         * @description Search the records the caller can see, with the Phase 1 filters.
         *
         *     :param params: Free text (titles, bodies, UUIDs, paths; blank or
         *         omitted matches everything), filters (namespaces, registration,
         *         project, state, needs approval, record type, draft), order and
         *         page (see :class:`~app.routers.request_params.SearchParams`).
         *     :param provider: Storage provider (overridden by tests).
         *     :param runtime: Startup configuration state (each hit's approval
         *         state follows the policy of its namespace).
         *     :param access: What the caller may read.
         *     :returns: The page.
         */
        get: operations["list_records_api_v1_records_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ns/{namespace}/records/{adr_uuid}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Record
         * @description Fetch an ADR's detail page.
         *
         *     Shows the published row, else the newest candidate.
         *
         *     ``approval.can_decide`` (and the blocked reason) is evaluated for
         *     the caller.
         *
         *     :param address: The ADR (namespace and UUID path parameters).
         *     :param provider: Storage provider (overridden by tests).
         *     :param runtime: Startup configuration state.
         *     :param settings: Application settings (for the stale threshold).
         *     :param caller: The caller, signed in or anonymous, and their access.
         *     :returns: The detail.
         *     :raises app.errors.NotFoundError: If the record does not exist or
         *         the caller may not see it.
         */
        get: operations["get_record_api_v1_ns__namespace__records__adr_uuid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ns/{namespace}/records/{adr_uuid}/candidates/{ref}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Candidate
         * @description Fetch the detail page of the candidate of an ADR read from *ref*.
         *
         *     :param address: The ADR and the candidate's git ref (path
         *         parameters; the ref may contain slashes).
         *     :param provider: Storage provider (overridden by tests).
         *     :param runtime: Startup configuration state.
         *     :param settings: Application settings (for the stale threshold).
         *     :param caller: The caller, signed in or anonymous, and their access.
         *     :returns: The detail.
         *     :raises app.errors.NotFoundError: If there is no row at *ref* the
         *         caller may see.
         */
        get: operations["get_candidate_api_v1_ns__namespace__records__adr_uuid__candidates__ref__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ns/{namespace}/records/{adr_uuid}/diff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Record Diff
         * @description Diff two stored snapshots of the record's ADR.
         *
         *     Needs ``read`` on the namespace
         *     (:func:`~app.auth.deps.require_comparable`), and reads with
         *     :attr:`~app.auth.access.CallerAccess.compare_visibility`. Only
         *     digests related to the record are accepted (404
         *     ``unknown_revision`` otherwise); see :mod:`app.services.diff`. A
         *     record the caller may not see answers like an unknown one.
         *
         *     :param address: The ADR and the optional ``ref`` query parameter
         *         (omitted for the published row).
         *     :param from_digest: Base digest (query ``from``).
         *     :param to_digest: Target digest (query ``to``).
         *     :param provider: Storage provider (overridden by tests).
         *     :param caller: The caller and their access.
         *     :returns: The diff, or ``base: null`` with ``reason:
         *         "no_prior_revision"``.
         */
        get: operations["get_record_diff_api_v1_ns__namespace__records__adr_uuid__diff_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Sources
         * @description List the stored source registrations the caller may see.
         *
         *     :param provider: Storage provider (overridden by tests).
         *     :param runtime: Startup configuration state.
         *     :param settings: Application settings (for the stale threshold).
         *     :param caller: The caller, with ``read`` or ``operate`` somewhere.
         *     :returns: One entry per visible registration, ordered by id.
         */
        get: operations["list_sources_api_v1_sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ns/{namespace}/sources/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Request Poll
         * @description Ask the namespace's runner to poll it, or one of its registrations.
         *
         *     Not guarded by :func:`~app.auth.deps.require_any`: a caller without
         *     any grant on the namespace gets the same 404 as for an unknown one.
         *
         *     :param namespace: The namespace.
         *     :param body: The registration to poll, if only one.
         *     :param response: The response (``Location`` header).
         *     :param caller: The signed-in caller; their display name is stored
         *         with the job.
         *     :param jobs: Storage and configuration.
         *     :returns: The pending job (HTTP 202).
         */
        post: operations["request_poll_api_v1_ns__namespace__sources_jobs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ns/{namespace}/sources/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Poll Job
         * @description Read a poll job.
         *
         *     :param namespace: The job's namespace.
         *     :param job_id: The job id.
         *     :param caller: The caller, with ``read`` or ``operate`` somewhere.
         *     :param jobs: Storage and configuration.
         *     :returns: The job.
         */
        get: operations["get_poll_job_api_v1_ns__namespace__sources_jobs__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sources/runners": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Runners
         * @description Describe the runner and newest jobs of each visible namespace.
         *
         *     :param caller: The caller, with ``read`` or ``operate`` somewhere.
         *     :param jobs: Storage and configuration.
         *     :returns: One entry per namespace the caller can read or operate.
         */
        get: operations["list_runners_api_v1_sources_runners_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/facets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Facets
         * @description List namespaces, sources and their projects with record counts.
         *
         *     :param provider: Storage provider (overridden by tests).
         *     :param runtime: Startup configuration state (namespace titles).
         *     :param access: What the caller may see.
         *     :returns: The facets of the namespaces the caller can see.
         */
        get: operations["get_facets_api_v1_facets_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/not-indexed": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Not Indexed
         * @description List the documents intake could not index, newest first.
         *
         *     :param params: Filters (namespaces, registration, project, reason
         *         code, intake) and page (see
         *         :class:`~app.routers.request_params.NotIndexedParams`).
         *     :param provider: Storage provider (overridden by tests).
         *     :param access: What the caller may read.
         *     :returns: The page of entries the caller may see.
         */
        get: operations["list_not_indexed_api_v1_not_indexed_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/not-indexed/entry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Not Indexed Entry
         * @description Fetch one entry with the content intake rejected.
         *
         *     :param location: Registration id, project path, file path and ref
         *         of the location.
         *     :param provider: Storage provider (overridden by tests).
         *     :param access: What the caller may read.
         *     :returns: The entry; ``content`` is ``null`` when it could not be
         *         read.
         *     :raises app.errors.UnknownOrHiddenError: If the location has no
         *         entry the caller may see (it may have been cleared since the
         *         list was read).
         */
        get: operations["get_not_indexed_entry_api_v1_not_indexed_entry_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ns/{namespace}/records/{adr_uuid}/decisions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Post Decision
         * @description Record an accept/reject decision for the record's current digest.
         *
         *     :param body: Action, optional comment and expected digest.
         *     :param address: The ADR and the optional ``ref`` query parameter of
         *         the candidate to decide (omitted for the published row).
         *     :param caller: The signed-in caller (``read`` required) and their
         *         access.
         *     :param provider: Storage provider (overridden by tests).
         *     :param runtime: Startup configuration state (approval policies).
         *     :returns: The stored event. It is never redacted: the record and
         *         its decisions are read with
         *         :attr:`~app.auth.access.CallerAccess.decide_visibility`, which
         *         sees only the namespaces the caller reads fully, so its
         *         ``actor_*``, ``comment`` and ``provenance`` are always set.
         */
        post: operations["post_decision_api_v1_ns__namespace__records__adr_uuid__decisions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/candidates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Put Candidate
         * @description Create or replace the candidate for (ADR UUID, ref).
         *
         *     :param request: The request.
         *     :param response: The response.
         *     :param credentials: Push-token bearer credentials.
         *     :param intake: Storage and registrations (503 if not synced).
         *     :returns: ADR UUID, server digest, issues and catalog path.
         */
        put: operations["put_candidate_api_v1_candidates_put"];
        /**
         * Post Candidate
         * @description Create a candidate; 409 ``candidate_exists`` if it already exists.
         *
         *     :param request: The request.
         *     :param response: The response.
         *     :param credentials: Push-token bearer credentials.
         *     :param intake: Storage and registrations (503 if not synced).
         *     :returns: ADR UUID, server digest, issues and catalog path.
         */
        post: operations["post_candidate_api_v1_candidates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/dev/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Dev Login
         * @description Create a dev session for the requested identity.
         *
         *     :param body: Subject, name, email and roles.
         *     :param settings: Application settings (issuer, roles claim path).
         *     :param sessions: The session service.
         *     :returns: 204 with the session cookie.
         *     :raises AuthUnavailableError: If no session key is configured.
         */
        post: operations["dev_login_auth_dev_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/dev/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Dev Roles
         * @description List the role names of the loaded catalog for dev sign-in presets.
         *
         *     Unauthenticated like the login route: the dev dialog calls it
         *     before anyone is signed in. It exposes role names, the namespaces
         *     they grant permissions on and the reviewer roles per namespace
         *     only, never reviewer users.
         *
         *     :param runtime: Startup state (loaded configuration).
         *     :returns: The roles granted access with their permissions per
         *         namespace and, per namespace, the reviewer roles of its approval
         *         policy.
         */
        get: operations["list_dev_roles_auth_dev_roles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * ApprovalOut
         * @description Approval state of a record's current content, for the caller.
         *
         *     ``redacted`` is true when the caller sees the record's namespace
         *     only at the published level: the history names no reviewer and
         *     holds no comment or provenance, and ``can_decide`` is false.
         */
        ApprovalOut: {
            state: components["schemas"]["ApprovalStateCode"];
            /** Needs Approval */
            needs_approval: boolean;
            /** Digest */
            digest: string;
            policy: components["schemas"]["PolicySummaryOut"];
            /** History */
            history: components["schemas"]["DecisionSummaryOut"][];
            /** Approvable */
            approvable: boolean;
            /** Approval Blocker */
            approval_blocker: string | null;
            /** Last Accepted Digest */
            last_accepted_digest: string | null;
            /** Can Decide */
            can_decide: boolean;
            /** Decide Blocked Code */
            decide_blocked_code: string | null;
            /** Decide Blocked Reason */
            decide_blocked_reason: string | null;
            divergence: components["schemas"]["DivergenceOut"] | null;
            /** Competing Candidates */
            competing_candidates: components["schemas"]["CompetingCandidateOut"][];
            /** Redacted */
            redacted: boolean;
        };
        /**
         * ApprovalStateCode
         * @description The seven approval states of a record's current content.
         * @enum {string}
         */
        ApprovalStateCode: "draft" | "policy_missing" | "not_required" | "accepted" | "rejected" | "changed_since_acceptance" | "pending";
        /**
         * CandidateResultOut
         * @description Outcome of ``PUT``/``POST /api/v1/candidates``.
         *
         *     ``namespace`` is the namespace of the pushing registration (and so
         *     of the ADR); ``catalog_path`` is the candidate's catalog page,
         *     ``/ns/{namespace}/records/{uuid}/candidates/{ref}``.
         */
        CandidateResultOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            /** Ref */
            ref: string;
            /** Digest */
            digest: string;
            /** Created */
            created: boolean;
            /** Updated */
            updated: boolean;
            /** Deduplicated */
            deduplicated: boolean;
            /** Issues */
            issues: components["schemas"]["IssueOut"][];
            /** Catalog Path */
            catalog_path: string;
        };
        /**
         * CompetingCandidateOut
         * @description Another candidate of the ADR with different content.
         */
        CompetingCandidateOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            /** Ref */
            ref: string;
            /** Path */
            path: string;
            /** Digest */
            digest: string;
            approval_state: components["schemas"]["ApprovalStateCode"];
            /** Approvable */
            approvable: boolean;
        };
        /**
         * ConfigErrorCode
         * @description Stable, machine-readable reason why a registration is disabled.
         *
         *     The readable ``config_error`` text stays the detailed explanation;
         *     the code lets the UI show plain-language copy.
         *
         *     - ``invalid_settings`` -- a field of the entry, its type-specific
         *       options or its ``scope`` failed validation (missing, wrong type,
         *       bad URL, unknown key, ...).
         *     - ``unknown_type`` -- the ``type`` is not a known source type.
         *     - ``type_unavailable`` -- the type is known but has no adapter in
         *       this build.
         *     - ``invalid_published_ref`` -- ``published_ref`` is not usable for
         *       the type.
         *     - ``removed_from_config`` -- the registration is stored but no
         *       longer in ``catalog.yaml``.
         *     - ``namespace_changed`` -- ``catalog.yaml`` gives a stored
         *       registration another namespace; it keeps the stored one and is
         *       disabled until it gets a new id.
         *     - ``other`` -- any other configuration error.
         * @enum {string}
         */
        ConfigErrorCode: "invalid_settings" | "unknown_type" | "type_unavailable" | "invalid_published_ref" | "removed_from_config" | "namespace_changed" | "other";
        /**
         * DecisionAction
         * @description Formal decision recorded by a reviewer.
         * @enum {string}
         */
        DecisionAction: "accepted" | "rejected";
        /**
         * DecisionIn
         * @description Body of ``POST /api/v1/ns/{namespace}/records/{uuid}/decisions``.
         */
        DecisionIn: {
            action: components["schemas"]["DecisionAction"];
            /** Comment */
            comment?: string | null;
            /**
             * Expected Digest
             * @description Digest the reviewer saw; 409 `digest_changed` if the record's content changed since.
             */
            expected_digest?: string | null;
        };
        /**
         * DecisionProvenanceOut
         * @description The decided row as it was at decision time.
         */
        DecisionProvenanceOut: {
            /** Kind */
            kind: string | null;
            /** Source Id */
            source_id: string | null;
            /** Project */
            project: string | null;
            /** Ref */
            ref: string | null;
            /** Path */
            path: string | null;
            /** Source Url */
            source_url: string | null;
        };
        /**
         * DecisionSummaryOut
         * @description One append-only decision event of the record's ADR.
         *
         *     ``actor_*``, ``comment`` and ``provenance`` are ``null`` when the
         *     caller sees the namespace only at the published level
         *     (``ApprovalOut.redacted``).
         */
        DecisionSummaryOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Digest */
            digest: string;
            /** Current Digest */
            current_digest: boolean;
            action: components["schemas"]["DecisionAction"];
            /** Actor Issuer */
            actor_issuer: string | null;
            /** Actor Subject */
            actor_subject: string | null;
            /** Actor Display */
            actor_display: string | null;
            /** Comment */
            comment: string | null;
            /** Policy Id */
            policy_id: string;
            /** Policy Version */
            policy_version: number;
            provenance: components["schemas"]["DecisionProvenanceOut"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * DevLoginIn
         * @description Identity of a dev session.
         */
        DevLoginIn: {
            /** Sub */
            sub: string;
            /** Name */
            name?: string | null;
            /** Email */
            email?: string | null;
            /** Roles */
            roles?: string[];
        };
        /**
         * DevNamespaceReviewersOut
         * @description The reviewer roles of one namespace's approval policy.
         */
        DevNamespaceReviewersOut: {
            /** Id */
            id: string;
            /** Reviewer Roles */
            reviewer_roles: string[];
        };
        /**
         * DevRoleNamespaceOut
         * @description What one role grants on one namespace.
         */
        DevRoleNamespaceOut: {
            /** Id */
            id: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
        };
        /**
         * DevRoleOut
         * @description One role granted access by the loaded catalog.
         */
        DevRoleOut: {
            /** Name */
            name: string;
            /**
             * Permissions
             * @description Every permission the role grants on some namespace.
             */
            permissions: components["schemas"]["Permission"][];
            /**
             * Namespaces
             * @description The namespaces it grants something on, in configuration order.
             */
            namespaces: components["schemas"]["DevRoleNamespaceOut"][];
        };
        /**
         * DevRolesOut
         * @description Role names of the loaded catalog, for dev sign-in presets.
         */
        DevRolesOut: {
            /** Roles */
            roles: components["schemas"]["DevRoleOut"][];
            /** Namespaces */
            namespaces: components["schemas"]["DevNamespaceReviewersOut"][];
        };
        /**
         * DiffEndpointOut
         * @description One side of a diff.
         */
        DiffEndpointOut: {
            /** Digest */
            digest: string;
            /** Label */
            label: string;
            /** Decided At */
            decided_at: string | null;
        };
        /**
         * DisplayStatus
         * @description Display status derived from inbound lifecycle links.
         * @enum {string}
         */
        DisplayStatus: "active" | "updated" | "obsoleted";
        /**
         * DivergenceKind
         * @description Kinds of published/accepted divergence (module docstring).
         * @enum {string}
         */
        DivergenceKind: "published_not_accepted" | "published_differs";
        /**
         * DivergenceOut
         * @description Content divergence between the rows of the record's ADR.
         */
        DivergenceOut: {
            kind: components["schemas"]["DivergenceKind"];
            /** Other Digest */
            other_digest: string;
            /** Other Rows */
            other_rows: components["schemas"]["RecordRefOut"][];
            /** Other Accepted */
            other_accepted: boolean;
            /** Message */
            message: string;
        };
        /**
         * ErrataSummaryOut
         * @description Counts of the record's errata for the top notice.
         *
         *     ``total``/``verified``/``reported``/``rejected``/``changed`` count
         *     published errata only (``not_required`` counts as verified);
         *     ``proposed`` counts candidate errata; ``draft`` counts draft errata,
         *     published or proposed, which are in none of the other counts.
         */
        ErrataSummaryOut: {
            /** Total */
            total: number;
            /** Verified */
            verified: number;
            /** Reported */
            reported: number;
            /** Rejected */
            rejected: number;
            /** Changed */
            changed: number;
            /** Proposed */
            proposed: number;
            /** Draft */
            draft: number;
        };
        /**
         * ErratumContentOut
         * @description The structured content of an erratum (on its own page).
         */
        ErratumContentOut: {
            type: components["schemas"]["ErratumType"] | null;
            /** Section */
            section: string | null;
            /** Reported By */
            reported_by: string | null;
            /** Reported Date */
            reported_date: string | null;
            /** Original Html */
            original_html: string | null;
            /** Corrected Html */
            corrected_html: string;
            /** Notes Html */
            notes_html: string | null;
        };
        /**
         * ErratumForOut
         * @description The decision an erratum corrects, resolved like outbound links.
         */
        ErratumForOut: {
            /** Namespace */
            namespace: string;
            /**
             * Uuid
             * Format: uuid
             */
            uuid: string;
            /** Title */
            title: string | null;
            /** Resolved */
            resolved: boolean;
        };
        /**
         * ErratumOut
         * @description One erratum (published or candidate) of the record being viewed.
         *
         *     ``approval_state`` is the erratum's own state: ``pending`` /
         *     ``policy_missing`` = reported, ``accepted`` = verified,
         *     ``rejected``, ``changed_since_acceptance``; ``not_required`` means
         *     no review is required; ``draft`` means it is still being written.
         *     ``has_content`` is false (and the content fields empty) for a row
         *     stored before erratum content was.
         */
        ErratumOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            kind: components["schemas"]["RecordState"];
            /** Ref */
            ref: string;
            /** Source Id */
            source_id: string;
            /** Project */
            project: string;
            /** Path */
            path: string;
            /** Title */
            title: string;
            type: components["schemas"]["ErratumType"] | null;
            /** Section */
            section: string | null;
            /** Reported By */
            reported_by: string | null;
            /** Reported Date */
            reported_date: string | null;
            /** Original Html */
            original_html: string | null;
            /** Corrected Html */
            corrected_html: string;
            /** Notes Html */
            notes_html: string | null;
            approval_state: components["schemas"]["ApprovalStateCode"];
            /** Approvable */
            approvable: boolean;
            /** Digest */
            digest: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Has Content */
            has_content: boolean;
        };
        /**
         * ErratumType
         * @description Kind of correction an erratum reports.
         * @enum {string}
         */
        ErratumType: "technical" | "editorial";
        /**
         * FacetNamespaceOut
         * @description One namespace with its record count, for the filter select.
         */
        FacetNamespaceOut: {
            /** Id */
            id: string;
            /** Title */
            title: string;
            /** Count */
            count: number;
        };
        /**
         * FacetProjectOut
         * @description Record count of one project within a source.
         */
        FacetProjectOut: {
            /** Project */
            project: string;
            /** Count */
            count: number;
        };
        /**
         * FacetSourceOut
         * @description One source's projects, for the filter select.
         */
        FacetSourceOut: {
            /** Namespace */
            namespace: string;
            /** Source Id */
            source_id: string;
            /** Count */
            count: number;
            /** Projects */
            projects: components["schemas"]["FacetProjectOut"][];
        };
        /**
         * FacetsOut
         * @description Filter options for the search UI.
         */
        FacetsOut: {
            /** Namespaces */
            namespaces: components["schemas"]["FacetNamespaceOut"][];
            /** Sources */
            sources: components["schemas"]["FacetSourceOut"][];
        };
        /**
         * FreshnessOut
         * @description Freshness of a record's owning registration.
         */
        FreshnessOut: {
            /** Last Attempt At */
            last_attempt_at: string | null;
            /** Last Success At */
            last_success_at: string | null;
            last_status: components["schemas"]["PollStatus"];
            /** Stale */
            stale: boolean;
            /** Intake */
            intake: components["schemas"]["IntakeKind"][];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * InboundLinkOut
         * @description A link from another record to the one being viewed.
         *
         *     ``draft`` is true when the linking record is a draft: the link is
         *     listed but does not change ``status`` yet. ``restricted`` is true
         *     when the caller cannot read the linking record: the link still
         *     counts for ``status`` and only names its type and
         *     ``source_namespace``; ``source_uuid`` and ``source_title`` are null
         *     and ``draft`` is false (a dormant link the caller cannot read is not
         *     listed). ``source_namespace`` is null too when the caller sees the
         *     viewed record's namespace only at the published level: it names no
         *     namespace the caller cannot read.
         */
        InboundLinkOut: {
            link_type: components["schemas"]["InboundType"];
            /** Source Namespace */
            source_namespace: string | null;
            /** Source Uuid */
            source_uuid: string | null;
            /** Source Title */
            source_title: string | null;
            /** Draft */
            draft: boolean;
            /** Restricted */
            restricted: boolean;
        };
        /**
         * InboundType
         * @description Reverse names of the ``updates`` / ``obsoletes`` links.
         * @enum {string}
         */
        InboundType: "updated_by" | "obsoleted_by";
        /**
         * IntakeKind
         * @description How content entered the catalog.
         * @enum {string}
         */
        IntakeKind: "poll" | "push";
        /**
         * IssueCode
         * @description Stable machine-readable validation issue codes.
         * @enum {string}
         */
        IssueCode: "bad_yaml" | "missing_frontmatter" | "missing_uuid" | "bad_uuid" | "bad_date" | "missing_date" | "unknown_field" | "bad_field_type" | "duplicate_uuid" | "fetch_failed" | "uuid_mismatch" | "published_ref_not_allowed" | "content_too_large" | "missing_target" | "unknown_namespace" | "legacy_alias" | "legacy_signoff" | "corrects_on_non_erratum" | "erratum_without_target" | "bad_encoding" | "bad_erratum_type" | "erratum_missing_corrected_text" | "erratum_unknown_section_heading" | "erratum_duplicate_section" | "erratum_targets_itself" | "erratum_relationship_ignored" | "erratum_target_other_namespace" | "erratum_target_is_erratum" | "legacy_erratum_format" | "obsolete_kind_field";
        /**
         * IssueCountsOut
         * @description Stored-issue counts of one record, by severity.
         */
        IssueCountsOut: {
            /** Error */
            error: number;
            /** Warning */
            warning: number;
        };
        /**
         * IssueOut
         * @description One validation finding.
         */
        IssueOut: {
            severity: components["schemas"]["Severity"];
            code: components["schemas"]["IssueCode"];
            /** Message */
            message: string;
        };
        /**
         * JobErrorOut
         * @description Why a job failed as a whole.
         */
        JobErrorOut: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /**
         * JobOutcomeOut
         * @description The poll of one registration by a job.
         */
        JobOutcomeOut: {
            /** Source Id */
            source_id: string;
            status: components["schemas"]["PollStatus"];
            /** Run Id */
            run_id: string | null;
        };
        /** @enum {string} */
        JobRunnerState: "ok" | "stale" | "none";
        JsonValue: JsonValue;
        /**
         * LinkType
         * @description Outbound relationship types, named as written in frontmatter.
         * @enum {string}
         */
        LinkType: "updates" | "obsoletes" | "corrects";
        /**
         * LogoutOut
         * @description Where to send the browser to end the IdP session too.
         */
        LogoutOut: {
            /** End Session Url */
            end_session_url: string | null;
        };
        /**
         * MeNamespaceOut
         * @description A namespace the caller has a grant on or that is public.
         */
        MeNamespaceOut: {
            /** Id */
            id: string;
            /** Title */
            title: string;
            /**
             * Public
             * @description Whether callers who cannot read it, signed-out visitors included, see its published records.
             */
            public: boolean;
            /**
             * Permissions
             * @description The caller's permissions on this namespace.
             */
            permissions: components["schemas"]["Permission"][];
            /** @description Whether the caller may decide in this namespace: needs read and eligibility under its approval policy. */
            reviewer: components["schemas"]["ReviewerOut"];
        };
        /**
         * MeOut
         * @description The caller, signed in or anonymous, and what they may do.
         */
        MeOut: {
            /**
             * Signed In
             * @description False for an anonymous caller (no session): no identity, no roles, and only the public namespaces.
             */
            signed_in: boolean;
            /**
             * Issuer
             * @description Null when not signed in.
             */
            issuer: string | null;
            /**
             * Subject
             * @description Null when not signed in.
             */
            subject: string | null;
            /**
             * Display
             * @description Null when not signed in.
             */
            display: string | null;
            /**
             * Email
             * @description Verified email; null when not signed in or unknown.
             */
            email: string | null;
            /** Roles */
            roles: string[];
            /**
             * Namespaces
             * @description Every namespace the caller has a grant on, and every public one, in configuration order.
             */
            namespaces: components["schemas"]["MeNamespaceOut"][];
        };
        /**
         * MetadataOut
         * @description Identity and authored metadata of one record.
         */
        MetadataOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            /** Decision Date */
            decision_date: string | null;
            /** Decision Date Inferred */
            decision_date_inferred: boolean;
            kind: components["schemas"]["RecordState"];
            record_kind: components["schemas"]["RecordKind"];
            /** Draft */
            draft: boolean;
            /** Title */
            title: string;
            title_source: components["schemas"]["TitleSource"];
            /** Digest */
            digest: string;
            /** Previous Digest */
            previous_digest: string | null;
        };
        /**
         * NamespaceRunnerOut
         * @description A namespace's ingest runner and its newest poll jobs.
         */
        NamespaceRunnerOut: {
            /** Namespace */
            namespace: string;
            /**
             * Expected
             * @description Whether the namespace has a pollable registration, so it needs a runner.
             */
            expected: boolean;
            state: components["schemas"]["RunnerState"];
            runner: components["schemas"]["RunnerOut"] | null;
            /**
             * Jobs
             * @description The newest jobs, newest first.
             */
            jobs: components["schemas"]["PollJobOut"][];
        };
        /**
         * NotIndexedDetailOut
         * @description A not-indexed entry with the content intake rejected.
         */
        NotIndexedDetailOut: {
            /** Namespace */
            namespace: string;
            /** Source Id */
            source_id: string;
            /** Project */
            project: string;
            /** Path */
            path: string;
            /** Ref */
            ref: string;
            origin: components["schemas"]["IntakeKind"];
            /** Reasons */
            reasons: components["schemas"]["IssueOut"][];
            /** Holder Uuid */
            holder_uuid: string | null;
            /** Source Url */
            source_url: string | null;
            /**
             * First Seen At
             * Format: date-time
             */
            first_seen_at: string;
            /**
             * Last Seen At
             * Format: date-time
             */
            last_seen_at: string;
            /** Has Content */
            has_content: boolean;
            /** Content */
            content: string | null;
        };
        /**
         * NotIndexedItemOut
         * @description One document intake could not index, addressed by its location.
         *
         *     ``namespace`` is the namespace of the location's registration.
         *     ``holder_uuid`` is set for a duplicate UUID: the ADR of that
         *     namespace that holds it (``/ns/{namespace}/records/{holder_uuid}``).
         */
        NotIndexedItemOut: {
            /** Namespace */
            namespace: string;
            /** Source Id */
            source_id: string;
            /** Project */
            project: string;
            /** Path */
            path: string;
            /** Ref */
            ref: string;
            origin: components["schemas"]["IntakeKind"];
            /** Reasons */
            reasons: components["schemas"]["IssueOut"][];
            /** Holder Uuid */
            holder_uuid: string | null;
            /** Source Url */
            source_url: string | null;
            /**
             * First Seen At
             * Format: date-time
             */
            first_seen_at: string;
            /**
             * Last Seen At
             * Format: date-time
             */
            last_seen_at: string;
            /** Has Content */
            has_content: boolean;
        };
        /**
         * NotIndexedPageOut
         * @description One page of the not-indexed list.
         */
        NotIndexedPageOut: {
            /** Items */
            items: components["schemas"]["NotIndexedItemOut"][];
            /** Total */
            total: number;
            /** Page */
            page: number;
            /** Page Size */
            page_size: number;
        };
        /**
         * OutboundLinkOut
         * @description One outbound link and how it resolved.
         *
         *     ``restricted`` is true when the caller cannot read the target's
         *     namespace: the link is a placeholder with the target's namespace and
         *     the authored UUID only; ``target_title`` is null and ``resolved`` is
         *     false, whether or not the target exists.
         */
        OutboundLinkOut: {
            link_type: components["schemas"]["LinkType"];
            /** Target Namespace */
            target_namespace: string;
            /**
             * Target Uuid
             * Format: uuid
             */
            target_uuid: string;
            /** Resolved */
            resolved: boolean;
            /** Target Title */
            target_title: string | null;
            /** Restricted */
            restricted: boolean;
        };
        /**
         * Permission
         * @description Permissions an IdP role can grant (review comes from the policy).
         * @enum {string}
         */
        Permission: "read" | "operate";
        /**
         * PolicyStatus
         * @description Configuration status of a namespace's approval policy.
         * @enum {string}
         */
        PolicyStatus: "configured" | "missing" | "invalid";
        /**
         * PolicySummaryOut
         * @description The approval policy of the record's namespace, or why it has none.
         */
        PolicySummaryOut: {
            status: components["schemas"]["PolicyStatus"];
            /** Id */
            id: string | null;
            /** Version */
            version: number | null;
            /** Required */
            required: boolean | null;
            /** Allow Self Approval */
            allow_self_approval: boolean | null;
        };
        /**
         * PollJobIn
         * @description Body of ``POST /api/v1/ns/{namespace}/sources/jobs``.
         */
        PollJobIn: {
            /**
             * Source Id
             * @description The registration to poll; omitted or null: every registration of the namespace.
             */
            source_id?: string | null;
        };
        /**
         * PollJobOut
         * @description A poll job of a namespace's ingest runner.
         */
        PollJobOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Namespace */
            namespace: string;
            /**
             * Source Id
             * @description The polled registration; null for the whole namespace.
             */
            source_id: string | null;
            trigger: components["schemas"]["PollTrigger"];
            state: components["schemas"]["PollJobState"];
            /**
             * Requested At
             * Format: date-time
             */
            requested_at: string;
            /** Started At */
            started_at: string | null;
            /** Finished At */
            finished_at: string | null;
            /** Requested By Display */
            requested_by_display: string | null;
            /** Outcome */
            outcome: components["schemas"]["JobOutcomeOut"][];
            error: components["schemas"]["JobErrorOut"] | null;
            /** @description Whether a runner will run the namespace's jobs: `none` when no runner is running. */
            runner: components["schemas"]["JobRunnerState"];
        };
        /**
         * PollJobState
         * @description Lifecycle state of a poll job.
         * @enum {string}
         */
        PollJobState: "pending" | "running" | "done" | "failed";
        /**
         * PollStatus
         * @description Outcome of the latest poll of a registration.
         * @enum {string}
         */
        PollStatus: "never" | "ok" | "partial" | "failed" | "disabled";
        /**
         * PollTrigger
         * @description Who asked for a poll job.
         * @enum {string}
         */
        PollTrigger: "api" | "cli" | "schedule";
        /**
         * ProvenanceOut
         * @description Where a record's content came from.
         *
         *     ``source_url`` is ``null`` at the published level: it can name a
         *     server path or an internal host, and source configuration is
         *     internal (ADR 0028).
         */
        ProvenanceOut: {
            /** Source Id */
            source_id: string;
            /** Project */
            project: string;
            /** Path */
            path: string;
            /** Ref */
            ref: string;
            /** Source Url */
            source_url: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * RecordDetailOut
         * @description Everything the record detail page shows.
         *
         *     At the published level (the caller sees the namespace only there)
         *     ``freshness`` and ``provenance.source_url`` are ``null``, since
         *     source state and location are internal, and ``diff_available`` is
         *     false, since the diff route refuses them.
         */
        RecordDetailOut: {
            metadata: components["schemas"]["MetadataOut"];
            /** Issues */
            issues: components["schemas"]["IssueOut"][];
            /** Rendered Html */
            rendered_html: string;
            provenance: components["schemas"]["ProvenanceOut"];
            freshness: components["schemas"]["FreshnessOut"] | null;
            /** Outbound Links */
            outbound_links: components["schemas"]["OutboundLinkOut"][];
            /** Inbound Links */
            inbound_links: components["schemas"]["InboundLinkOut"][];
            /** Errata */
            errata: components["schemas"]["ErratumOut"][];
            errata_summary: components["schemas"]["ErrataSummaryOut"];
            erratum: components["schemas"]["ErratumContentOut"] | null;
            erratum_for: components["schemas"]["ErratumForOut"] | null;
            status: components["schemas"]["DisplayStatus"];
            /** Siblings */
            siblings: components["schemas"]["SiblingOut"][];
            /** Legacy Signoff Unverified */
            legacy_signoff_unverified: string[];
            approval: components["schemas"]["ApprovalOut"];
            /** Diff Available */
            diff_available: boolean;
        };
        /**
         * RecordDiffOut
         * @description A unified diff between two stored snapshots of one ADR.
         */
        RecordDiffOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            base: components["schemas"]["DiffEndpointOut"] | null;
            target: components["schemas"]["DiffEndpointOut"];
            /** Reason */
            reason: string | null;
            /** Unified Diff */
            unified_diff: string;
            /** Identical */
            identical: boolean;
            /** Lines Added */
            lines_added: number;
            /** Lines Removed */
            lines_removed: number;
        };
        /**
         * RecordKind
         * @description Kind of ADR record.
         * @enum {string}
         */
        RecordKind: "decision" | "erratum";
        /**
         * RecordRefOut
         * @description One row of an ADR: its identity and the ref it was read from.
         */
        RecordRefOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            /** Ref */
            ref: string;
        };
        /**
         * RecordState
         * @description Lifecycle state of a stored record row.
         * @enum {string}
         */
        RecordState: "published" | "candidate";
        /**
         * RecordTypeFilter
         * @description Which record kinds a search returns.
         * @enum {string}
         */
        RecordTypeFilter: "decision" | "erratum" | "all";
        /**
         * ReviewerOut
         * @description Whether the caller may record approval decisions, and why.
         */
        ReviewerOut: {
            /** Eligible */
            eligible: boolean;
            /** Reason */
            reason: string;
        };
        /**
         * RunnerActivity
         * @description What an ingest runner is doing.
         * @enum {string}
         */
        RunnerActivity: "idle" | "polling";
        /**
         * RunnerOut
         * @description A namespace's ingest runner as it last reported itself.
         */
        RunnerOut: {
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /**
             * Heartbeat At
             * Format: date-time
             */
            heartbeat_at: string;
            /** Stopped At */
            stopped_at: string | null;
            /**
             * Poll Interval Minutes
             * @description Its schedule; 0 polls on request only.
             */
            poll_interval_minutes: number;
            /** Next Poll At */
            next_poll_at: string | null;
            activity: components["schemas"]["RunnerActivity"];
        };
        /**
         * RunnerState
         * @description What the web says about a namespace's runner.
         * @enum {string}
         */
        RunnerState: "ok" | "stale" | "none" | "stopped";
        /**
         * SearchItemOut
         * @description One search result row.
         */
        SearchItemOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            /** Title */
            title: string;
            /** Source Id */
            source_id: string;
            /** Project */
            project: string;
            /** Path */
            path: string;
            /** Ref */
            ref: string;
            kind: components["schemas"]["RecordState"];
            record_kind: components["schemas"]["RecordKind"];
            approval_state: components["schemas"]["ApprovalStateCode"];
            /** Approvable */
            approvable: boolean;
            issue_counts: components["schemas"]["IssueCountsOut"];
            /** Erratum For Title */
            erratum_for_title: string | null;
        };
        /**
         * SearchPageOut
         * @description One page of search results.
         */
        SearchPageOut: {
            /** Items */
            items: components["schemas"]["SearchItemOut"][];
            /** Total */
            total: number;
            /** Page */
            page: number;
            /** Page Size */
            page_size: number;
        };
        /**
         * SearchSort
         * @description Result order of :meth:`app.storage.port.CatalogStore.search`.
         *
         *     Every order ends with the lower-cased title and the row key
         *     (namespace, ADR UUID, state, ref), so pages are stable even when
         *     the leading key ties.
         *
         *     - ``relevance``: text rank, best first; without a text query it
         *       is the same as ``title``.
         *     - ``title``: lower-cased title A-Z.
         *     - ``recent``: ``record.updated_at`` (when the content digest last
         *       changed), newest first.
         * @enum {string}
         */
        SearchSort: "relevance" | "title" | "recent";
        /**
         * SessionOut
         * @description Whether the browser has a usable session, and until when.
         */
        SessionOut: {
            /** Authenticated */
            authenticated: boolean;
            /**
             * Expires At
             * @description When the session ends without further activity (never after its absolute expiry); omitted when not authenticated.
             */
            expires_at?: string | null;
        };
        /**
         * Severity
         * @description Severity of a validation issue.
         * @enum {string}
         */
        Severity: "error" | "warning";
        /**
         * SiblingOut
         * @description One published or candidate row of the same ADR.
         */
        SiblingOut: {
            /** Namespace */
            namespace: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            kind: components["schemas"]["RecordState"];
            /** Source Id */
            source_id: string;
            /** Project */
            project: string;
            /** Path */
            path: string;
            /** Ref */
            ref: string;
            /** Digest */
            digest: string;
            /** Title */
            title: string;
            /** Decision Date */
            decision_date: string | null;
            /** Decision Date Inferred */
            decision_date_inferred: boolean;
            approval_state: components["schemas"]["ApprovalStateCode"];
            /** Approvable */
            approvable: boolean;
        };
        /**
         * SourceOut
         * @description One source registration's configuration and freshness.
         */
        SourceOut: {
            /** Id */
            id: string;
            /** Namespace */
            namespace: string;
            /** Type */
            type: string;
            /** Enabled */
            enabled: boolean;
            /**
             * Config Error
             * @description Null unless the caller operates the namespace.
             */
            config_error: string | null;
            /** @description Null unless the caller operates the namespace. */
            config_error_code: components["schemas"]["ConfigErrorCode"] | null;
            /** Intake */
            intake: components["schemas"]["IntakeKind"][];
            /** Published Ref */
            published_ref: string;
            /** Last Attempt At */
            last_attempt_at: string | null;
            /** Last Success At */
            last_success_at: string | null;
            last_status: components["schemas"]["PollStatus"];
            /** @description Null unless the caller operates the namespace. */
            last_error: components["schemas"]["JsonValue"];
            /** Stale */
            stale: boolean;
            /** Not Indexed Count */
            not_indexed_count: number;
        };
        /**
         * TitleSource
         * @description Where the display title came from.
         * @enum {string}
         */
        TitleSource: "frontmatter" | "h1" | "filename";
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        _Health: {
            [key: string]: string | number | null;
        };};
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    healthz_healthz_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["_Health"];
                };
            };
        };
    };
    login_auth_login_get: {
        parameters: {
            query?: {
                return_to?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            302: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description OIDC is not configured */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    callback_auth_callback_get: {
        parameters: {
            query?: {
                code?: string | null;
                state?: string | null;
                error?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/html": string;
                };
            };
            /** @description The sign-in failed (HTML page) */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    landing_script_auth_landing_js_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    session_status_auth_session_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionOut"];
                };
            };
        };
    };
    logout_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LogoutOut"];
                };
            };
            /** @description CSRF check failed (csrf_failed) */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_me_api_v1_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MeOut"];
                };
            };
        };
    };
    list_records_api_v1_records_get: {
        parameters: {
            query?: {
                /** @description Free text search. */
                q?: string | null;
                /** @description Only these namespaces (repeatable); omitted: every namespace the caller can read. */
                namespace?: string[] | null;
                /** @description Registration id. */
                source?: string | null;
                /** @description Project path. */
                project?: string | null;
                /** @description state */
                state?: components["schemas"]["RecordState"] | null;
                /** @description Only records whose current content does not satisfy the policy: pending, rejected, changed since acceptance, or policy missing. */
                needs_approval?: boolean;
                /** @description Which records to return: `decision` (default), `erratum`, or `all`. Combines with every other filter. */
                record_type?: components["schemas"]["RecordTypeFilter"];
                /** @description `true`: only drafts; `false`: leave drafts out; omitted: both. Combines with every other filter. */
                draft?: boolean | null;
                /** @description Result order: `relevance` (text rank, best first), `title` (A-Z) or `recent` (content last changed, newest first). Default: `relevance` when `q` is set, else `title`; `relevance` without `q` falls back to `title`. Ties are broken by title, then namespace, UUID, state and ref. */
                sort?: components["schemas"]["SearchSort"] | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SearchPageOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_record_api_v1_ns__namespace__records__adr_uuid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Namespace of the ADR. */
                namespace: string;
                /** @description The ADR's authored UUID. */
                adr_uuid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecordDetailOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_candidate_api_v1_ns__namespace__records__adr_uuid__candidates__ref__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Namespace of the ADR. */
                namespace: string;
                /** @description The ADR's authored UUID. */
                adr_uuid: string;
                /** @description The candidate's git ref; may contain /. */
                ref: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecordDetailOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_record_diff_api_v1_ns__namespace__records__adr_uuid__diff_get: {
        parameters: {
            query?: {
                /** @description Base digest; default: last decided snapshot, else the previous revision. */
                from?: string | null;
                /** @description Target digest; default: the current digest. */
                to?: string | null;
                /** @description Ref of a candidate; omitted: the published row (or, without one, the newest candidate). */
                ref?: string | null;
            };
            header?: never;
            path: {
                /** @description Namespace of the ADR. */
                namespace: string;
                /** @description The ADR's authored UUID. */
                adr_uuid: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecordDiffOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_sources_api_v1_sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceOut"][];
                };
            };
        };
    };
    request_poll_api_v1_ns__namespace__sources_jobs_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description The namespace. */
                namespace: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PollJobIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PollJobOut"];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_poll_job_api_v1_ns__namespace__sources_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description The namespace. */
                namespace: string;
                /** @description The job id. */
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PollJobOut"];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_runners_api_v1_sources_runners_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NamespaceRunnerOut"][];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_facets_api_v1_facets_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FacetsOut"];
                };
            };
        };
    };
    list_not_indexed_api_v1_not_indexed_get: {
        parameters: {
            query?: {
                /** @description Only these namespaces (repeatable); omitted: every namespace the caller can read. */
                namespace?: string[] | null;
                /** @description Registration. */
                source_id?: string | null;
                /** @description Project path. */
                project?: string | null;
                /** @description Only entries carrying this reason code. */
                reason?: components["schemas"]["IssueCode"] | null;
                /** @description Only entries found by `poll` or `push`. */
                origin?: components["schemas"]["IntakeKind"] | null;
                page?: number;
                page_size?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NotIndexedPageOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_not_indexed_entry_api_v1_not_indexed_entry_get: {
        parameters: {
            query: {
                /** @description Registration id of the location. */
                source_id: string;
                /** @description Project path of the location. */
                project: string;
                /** @description File path of the location. */
                path: string;
                /** @description Ref of the location. */
                ref: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NotIndexedDetailOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    post_decision_api_v1_ns__namespace__records__adr_uuid__decisions_post: {
        parameters: {
            query?: {
                /** @description Ref of a candidate; omitted: the published row (or, without one, the newest candidate). */
                ref?: string | null;
            };
            header?: never;
            path: {
                /** @description Namespace of the ADR. */
                namespace: string;
                /** @description The ADR's authored UUID. */
                adr_uuid: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DecisionIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DecisionSummaryOut"];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    put_candidate_api_v1_candidates_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Source Id */
                    source_id: string;
                    /**
                     * Project
                     * @description Owning project path.
                     */
                    project: string;
                    /**
                     * Adr Uuid
                     * Format: uuid
                     * @description UUID of the pushed ADR.
                     */
                    adr_uuid: string;
                    /**
                     * Ref
                     * @description Branch/ref the content comes from.
                     */
                    ref: string;
                    /**
                     * Content
                     * @description The complete Markdown file.
                     */
                    content: string;
                    /**
                     * Path
                     * @description File path inside the project (for title/date fallbacks and provenance); default `<registration path>/<adr_uuid>.md`.
                     */
                    path?: string | null;
                    /**
                     * Delivery Id
                     * @description CI event/delivery id for retry dedup.
                     */
                    delivery_id?: string | null;
                    /**
                     * Author
                     * @description Author email (self-approval check).
                     */
                    author?: string | null;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateResultOut"];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    post_candidate_api_v1_candidates_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": {
                    /** Source Id */
                    source_id: string;
                    /**
                     * Project
                     * @description Owning project path.
                     */
                    project: string;
                    /**
                     * Adr Uuid
                     * Format: uuid
                     * @description UUID of the pushed ADR.
                     */
                    adr_uuid: string;
                    /**
                     * Ref
                     * @description Branch/ref the content comes from.
                     */
                    ref: string;
                    /**
                     * Content
                     * @description The complete Markdown file.
                     */
                    content: string;
                    /**
                     * Path
                     * @description File path inside the project (for title/date fallbacks and provenance); default `<registration path>/<adr_uuid>.md`.
                     */
                    path?: string | null;
                    /**
                     * Delivery Id
                     * @description CI event/delivery id for retry dedup.
                     */
                    delivery_id?: string | null;
                    /**
                     * Author
                     * @description Author email (self-approval check).
                     */
                    author?: string | null;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateResultOut"];
                };
            };
            /** @description Error body `{detail, code, hint}`. */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Error body `{detail, code, hint}`. */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    dev_login_auth_dev_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DevLoginIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description CSRF check failed (csrf_failed) */
            403: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_dev_roles_auth_dev_roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DevRolesOut"];
                };
            };
        };
    };
}
