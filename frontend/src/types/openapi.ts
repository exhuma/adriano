/**
 * Generated from the backend OpenAPI schema. Do not hand-edit.
 * Regenerate with `npm run gen:types` (see scripts/gen-types.mjs).
 */

export interface paths {
    "/auth/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Session
         * @description Tell whether somebody is signed in, and who.
         */
        get: operations["_session_auth_session_get"];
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
         * @description Send the browser to the identity provider.
         */
        get: operations["_login_auth_login_get"];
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
         * Turnstile Sign In Callback
         * @description Take the browser back in from the identity provider.
         */
        get: operations["turnstile_sign_in_callback_auth_callback_get"];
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
         * @description Serve the script as a file, since many pages forbid scripts within them.
         */
        get: operations["_landing_script_auth_landing_js_get"];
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
         * @description End the session. Return where to sign out at the provider, if at all.
         */
        post: operations["_logout_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/tokens": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Tokens
         * @description List the agent tokens of the user; for admins, those of everyone.
         */
        get: operations["_list_tokens_auth_tokens_get"];
        put?: never;
        /**
         * Create Token
         * @description Create an agent token. This answer is the only one that contains it.
         */
        post: operations["_create_token_auth_tokens_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/auth/tokens/{token_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Token
         * @description Delete an agent token.
         */
        delete: operations["_delete_token_auth_tokens__token_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/healthz": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Healthz
         * @description Report whether the application works.
         *
         *     :param response: Outgoing response, used to set the status code.
         *     :param settings: Application settings (version).
         *     :param provider: Storage provider.
         *     :returns: ``status``, ``database``, ``runners`` and ``version``.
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
         *     :param settings: Application settings (who may create spaces).
         *     :returns: Identity, visible spaces, and what the caller may do.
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
    "/api/v1/spaces": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Spaces
         * @description List the spaces the caller sees.
         *
         *     :param caller: The caller, signed in or anonymous.
         *     :returns: The spaces by short name.
         */
        get: operations["list_spaces_api_v1_spaces_get"];
        put?: never;
        /**
         * Create Space
         * @description Create a space; its creator gets every permission.
         *
         *     :param body: The new space.
         *     :param user: The person.
         *     :param library: The services.
         *     :param settings: Application settings (who may create spaces).
         *     :returns: The space.
         *     :raises ForbiddenError: If the person may not create spaces.
         */
        post: operations["create_space_api_v1_spaces_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Space
         * @description Describe one space.
         *
         *     :param space: Short name of the space.
         *     :param caller: The caller, signed in or anonymous.
         *     :returns: The space.
         *     :raises UnknownOrHiddenError: If the caller doesn't see it.
         */
        get: operations["get_space_api_v1_spaces__space__get"];
        /**
         * Change Space
         * @description Change the name, the runners and the settings of a space.
         *
         *     :param space: Short name of the space.
         *     :param body: Everything that can change.
         *     :param user: A manager; to open the space, also an admin.
         *     :param library: The services.
         *     :returns: The space.
         */
        put: operations["change_space_api_v1_spaces__space__put"];
        post?: never;
        /**
         * Delete Space
         * @description Delete a space with its sources and records.
         *
         *     :param space: Short name of the space.
         *     :param user: A manager.
         *     :param library: The services.
         *     :raises ConflictError: If somebody has accepted or rejected an ADR in
         *         the space: verdicts are never deleted.
         */
        delete: operations["delete_space_api_v1_spaces__space__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/members": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Members
         * @description List the people of a space, for everybody with a permission in it.
         *
         *     :param space: Short name of the space.
         *     :param user: The caller.
         *     :param library: The services.
         *     :returns: The people by name.
         */
        get: operations["list_members_api_v1_spaces__space__members_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/members/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Change Member
         * @description Replace the permissions of a member.
         *
         *     :param space: Short name of the space.
         *     :param user_id: Id of the member.
         *     :param body: The new permissions.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The member.
         */
        put: operations["change_member_api_v1_spaces__space__members__user_id__put"];
        post?: never;
        /**
         * Remove Member
         * @description Remove a member. Everybody may remove themselves.
         *
         *     :param space: Short name of the space.
         *     :param user_id: Id of the member.
         *     :param user: A manager, or the member.
         *     :param library: The services.
         */
        delete: operations["remove_member_api_v1_spaces__space__members__user_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Roles
         * @description List the linked roles, for everybody with a permission in the space.
         *
         *     :param space: Short name of the space.
         *     :param user: The caller.
         *     :param library: The services.
         *     :returns: The roles by name.
         */
        get: operations["list_roles_api_v1_spaces__space__roles_get"];
        /**
         * Link Role
         * @description Give everybody with a role these permissions, replacing older ones.
         *
         *     :param space: Short name of the space.
         *     :param body: The role and its permissions.
         *     :param user: A manager who is an admin of the instance.
         *     :param library: The services.
         *     :returns: The linked role.
         */
        put: operations["link_role_api_v1_spaces__space__roles_put"];
        post?: never;
        /**
         * Unlink Role
         * @description Take the permissions of a role away.
         *
         *     :param space: Short name of the space.
         *     :param role: Name of the role; it may contain slashes.
         *     :param user: A manager who is an admin of the instance.
         *     :param library: The services.
         */
        delete: operations["unlink_role_api_v1_spaces__space__roles_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/invitations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Invitations
         * @description List the open invitations.
         *
         *     :param space: Short name of the space.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The invitations, those that end soon first.
         */
        get: operations["list_invitations_api_v1_spaces__space__invitations_get"];
        put?: never;
        /**
         * Invite
         * @description Create an invitation that works once.
         *
         *     :param space: Short name of the space.
         *     :param body: What it offers.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The invitation with its token, shown only here.
         */
        post: operations["invite_api_v1_spaces__space__invitations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/invitations/{invitation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Withdraw Invitation
         * @description Withdraw an invitation; its token stops working.
         *
         *     :param space: Short name of the space.
         *     :param invitation_id: Id of the invitation.
         *     :param user: A manager.
         *     :param library: The services.
         */
        delete: operations["withdraw_invitation_api_v1_spaces__space__invitations__invitation_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/invitations/lookup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Look At Invitation
         * @description Tell what an invitation offers, before it is accepted.
         *
         *     :param body: The token of the invitation.
         *     :param _user: The person; they must be signed in.
         *     :param library: The services.
         *     :returns: The space and the permissions.
         */
        post: operations["look_at_invitation_api_v1_invitations_lookup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/invitations/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Invitation
         * @description Become a member of the space.
         *
         *     :param body: The token of the invitation.
         *     :param user: The person.
         *     :param library: The services.
         *     :returns: The space.
         */
        post: operations["accept_invitation_api_v1_invitations_accept_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/managers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Appoint Manager
         * @description Give an abandoned space a new manager; only for admins.
         *
         *     :param space: Short name of the space.
         *     :param body: Who becomes a manager.
         *     :param user: An admin of the instance.
         *     :param library: The services.
         */
        post: operations["appoint_manager_api_v1_spaces__space__managers_post"];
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
         * @description List the sources of every space the caller reads.
         *
         *     :param caller: The caller, with ``read`` somewhere.
         *     :param provider: Storage provider.
         *     :returns: The sources by space, each space in its own order.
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
    "/api/v1/spaces/{space}/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Space Sources
         * @description List the sources of a space with their settings.
         *
         *     :param space: Short name of the space.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The sources in their order.
         */
        get: operations["list_space_sources_api_v1_spaces__space__sources_get"];
        put?: never;
        /**
         * Add Source
         * @description Add a source after the others and queue its first sync.
         *
         *     :param space: Short name of the space.
         *     :param body: The new source.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The source.
         */
        post: operations["add_source_api_v1_spaces__space__sources_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/sources/order": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Reorder Sources
         * @description Put the sources in an order; it decides which waiting file gets a UUID.
         *
         *     :param space: Short name of the space.
         *     :param body: The new order.
         *     :param user: A manager.
         *     :param library: The services.
         */
        put: operations["reorder_sources_api_v1_spaces__space__sources_order_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Change Source
         * @description Change a source and queue a sync.
         *
         *     :param space: Short name of the space.
         *     :param source_id: Id of the source.
         *     :param body: What can change.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The source.
         */
        put: operations["change_source_api_v1_spaces__space__sources__source_id__put"];
        post?: never;
        /**
         * Remove Source
         * @description Remove a source with its records; verdicts stay.
         *
         *     The other sources of the space are read again: one of them may have
         *     a file that waited for the UUID of a removed record.
         *
         *     :param space: Short name of the space.
         *     :param source_id: Id of the source.
         *     :param user: A manager.
         *     :param library: The services.
         */
        delete: operations["remove_source_api_v1_spaces__space__sources__source_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/sources/{source_id}/sync": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Sync Now
         * @description Queue a sync, unless one is waiting already.
         *
         *     :param space: Short name of the space.
         *     :param source_id: Id of the source.
         *     :param user: A manager.
         *     :param library: The services.
         */
        post: operations["sync_now_api_v1_spaces__space__sources__source_id__sync_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/sources/{source_id}/push-tokens": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Push Tokens
         * @description List the push tokens of a source.
         *
         *     :param space: Short name of the space.
         *     :param source_id: Id of the source.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The tokens without their values, oldest first.
         */
        get: operations["list_push_tokens_api_v1_spaces__space__sources__source_id__push_tokens_get"];
        put?: never;
        /**
         * Create Push Token
         * @description Create a token for a CI job to push candidates with.
         *
         *     :param space: Short name of the space.
         *     :param source_id: Id of the source.
         *     :param body: What the token is for.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The token with its value, shown only here.
         */
        post: operations["create_push_token_api_v1_spaces__space__sources__source_id__push_tokens_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/sources/{source_id}/push-tokens/{token_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Push Token
         * @description Delete a push token; it stops working at once.
         *
         *     :param space: Short name of the space.
         *     :param source_id: Id of the source.
         *     :param token_id: Id of the token.
         *     :param user: A manager.
         *     :param library: The services.
         */
        delete: operations["delete_push_token_api_v1_spaces__space__sources__source_id__push_tokens__token_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/runners": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Space Runners
         * @description List the runners that may work for a space.
         *
         *     :param space: Short name of the space.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: Its own runners, and the shared ones if it accepts them.
         */
        get: operations["list_space_runners_api_v1_spaces__space__runners_get"];
        put?: never;
        /**
         * Create Space Runner
         * @description Create a runner of a space.
         *
         *     :param space: Short name of the space.
         *     :param body: Its name.
         *     :param user: A manager.
         *     :param library: The services.
         *     :returns: The runner with its token, shown only here.
         */
        post: operations["create_space_runner_api_v1_spaces__space__runners_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/runners/{runner_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Space Runner
         * @description Delete a runner of a space; its token stops working at once.
         *
         *     :param space: Short name of the space.
         *     :param runner_id: Id of the runner.
         *     :param user: A manager.
         *     :param library: The services.
         */
        delete: operations["delete_space_runner_api_v1_spaces__space__runners__runner_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runners": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Shared Runners
         * @description List the shared runners.
         *
         *     :param user: An admin of the instance.
         *     :param library: The services.
         *     :returns: The runners by name.
         */
        get: operations["list_shared_runners_api_v1_runners_get"];
        put?: never;
        /**
         * Create Shared Runner
         * @description Create a runner for all spaces that accept shared runners.
         *
         *     :param body: Its name.
         *     :param user: An admin of the instance.
         *     :param library: The services.
         *     :returns: The runner with its token, shown only here.
         */
        post: operations["create_shared_runner_api_v1_runners_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/runners/{runner_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Shared Runner
         * @description Delete a shared runner; its token stops working at once.
         *
         *     :param runner_id: Id of the runner.
         *     :param user: An admin of the instance.
         *     :param library: The services.
         */
        delete: operations["delete_shared_runner_api_v1_runners__runner_id__delete"];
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
         * @description Search the records the caller can see, with filters.
         *
         *     :param params: Free text (titles, bodies, UUIDs, paths; blank or
         *         omitted matches everything), filters (spaces, source,
         *         project, state, needs approval, record type, draft), order and
         *         page (see :class:`~app.routers.request_params.SearchParams`).
         *     :param provider: Storage provider (overridden by tests).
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
    "/api/v1/spaces/{space}/records/{adr_uuid}": {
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
         *     :param address: The ADR (space and UUID path parameters).
         *     :param provider: Storage provider (overridden by tests).
         *     :param caller: The caller, signed in or anonymous, and their access.
         *     :returns: The detail.
         *     :raises app.errors.NotFoundError: If the record does not exist or
         *         the caller may not see it.
         */
        get: operations["get_record_api_v1_spaces__space__records__adr_uuid__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/records/{adr_uuid}/candidates/{ref}": {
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
         *     :param caller: The caller, signed in or anonymous, and their access.
         *     :returns: The detail.
         *     :raises app.errors.NotFoundError: If there is no row at *ref* the
         *         caller may see.
         */
        get: operations["get_candidate_api_v1_spaces__space__records__adr_uuid__candidates__ref__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/spaces/{space}/records/{adr_uuid}/diff": {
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
         *     Needs ``read`` on the space
         *     (:func:`~app.auth.deps.require_comparable`), and reads with
         *     :attr:`~app.auth.access.CallerAccess.read_visibility`. Only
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
        get: operations["get_record_diff_api_v1_spaces__space__records__adr_uuid__diff_get"];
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
         * @description List spaces, sources and their projects with record counts.
         *
         *     :param provider: Storage provider (overridden by tests).
         *     :param access: What the caller may see.
         *     :returns: The facets of the spaces the caller can see.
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
         *     :param params: Filters (spaces, source, project, reason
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
         *     :param location: Source id, project path, file path and ref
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
    "/api/v1/spaces/{space}/records/{adr_uuid}/decisions": {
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
         *     :returns: The stored event. It is never redacted: the record and
         *         its decisions are read with
         *         :attr:`~app.auth.access.CallerAccess.read_visibility`, which
         *         sees only the spaces the caller reads fully, so its
         *         ``actor_*``, ``comment`` and ``provenance`` are always set.
         */
        post: operations["post_decision_api_v1_spaces__space__records__adr_uuid__decisions_post"];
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
         *     :param provider: Storage provider.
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
         *     :param provider: Storage provider.
         *     :returns: ADR UUID, server digest, issues and catalog path.
         */
        post: operations["post_candidate_api_v1_candidates_post"];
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
         *     ``redacted`` is true when the caller sees the record's space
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
         * @description The six approval states of a record's current content.
         * @enum {string}
         */
        ApprovalStateCode: "draft" | "not_required" | "accepted" | "rejected" | "changed_since_acceptance" | "pending";
        /**
         * CandidateResultOut
         * @description Outcome of ``PUT``/``POST /api/v1/candidates``.
         *
         *     ``space`` is the space of the source (and so
         *     of the ADR); ``catalog_path`` is the candidate's catalog page,
         *     ``/spaces/{space}/records/{uuid}/candidates/{ref}``.
         */
        CandidateResultOut: {
            /** Space */
            space: string;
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
            /** Space */
            space: string;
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
        CredentialIn: components["schemas"]["NoCredentialIn"] | components["schemas"]["RunnerCredentialIn"] | components["schemas"]["StoredCredentialIn"];
        /**
         * CredentialOut
         * @description How a source is read; never the token itself.
         */
        CredentialOut: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "none" | "runner" | "stored";
            /**
             * Name
             * @description Name of the token at the runner, for `runner`.
             */
            name: string | null;
        };
        /**
         * DecisionAction
         * @description Formal decision recorded by a reviewer.
         * @enum {string}
         */
        DecisionAction: "accepted" | "rejected";
        /**
         * DecisionIn
         * @description Body of ``POST /api/v1/spaces/{space}/records/{uuid}/decisions``.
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
            /** Source */
            source: string | null;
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
         *     caller sees the space only at the published level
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
            /** Actor Id */
            actor_id: string | null;
            /** Actor Display */
            actor_display: string | null;
            /** Comment */
            comment: string | null;
            provenance: components["schemas"]["DecisionProvenanceOut"] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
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
            /** Space */
            space: string;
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
         *     ``approval_state`` is the erratum's own state: ``pending`` =
         *     reported, ``accepted`` = verified,
         *     ``rejected``, ``changed_since_acceptance``; ``not_required`` means
         *     no review is required; ``draft`` means it is still being written.
         *     ``has_content`` is false (and the content fields empty) for a row
         *     stored before erratum content was.
         */
        ErratumOut: {
            /** Space */
            space: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            kind: components["schemas"]["RecordState"];
            /** Ref */
            ref: string;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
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
            /** Space */
            space: string;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
            /** Count */
            count: number;
            /** Projects */
            projects: components["schemas"]["FacetProjectOut"][];
        };
        /**
         * FacetSpaceOut
         * @description One space with its record count, for the filter select.
         */
        FacetSpaceOut: {
            /** Slug */
            slug: string;
            /** Name */
            name: string;
            /** Count */
            count: number;
        };
        /**
         * FacetsOut
         * @description Filter options for the search UI.
         */
        FacetsOut: {
            /** Spaces */
            spaces: components["schemas"]["FacetSpaceOut"][];
            /** Sources */
            sources: components["schemas"]["FacetSourceOut"][];
        };
        /**
         * FreshnessOut
         * @description Whether a record still shows what its source holds.
         */
        FreshnessOut: {
            /** Last Attempt At */
            last_attempt_at: string | null;
            /** Last Success At */
            last_success_at: string | null;
            last_status: components["schemas"]["SyncStatus"];
            /** Stale */
            stale: boolean;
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
         *     Only links from the space of the viewed record change ``status``.
         *     ``draft`` is true when the linking record is a draft: the link is
         *     listed but does not change ``status`` yet. ``restricted`` is true
         *     when the caller cannot read the linking record: the link only names
         *     its type and ``source_space``; ``source_uuid`` and ``source_title`` are null
         *     and ``draft`` is false (a dormant link the caller cannot read is not
         *     listed). ``source_space`` is null too when the caller sees the
         *     viewed record's space only at the published level: it names no
         *     space the caller cannot read.
         */
        InboundLinkOut: {
            link_type: components["schemas"]["InboundType"];
            /** Source Space */
            source_space: string | null;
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
         * @description How content entered the catalog: by a sync or pushed by CI.
         * @enum {string}
         */
        IntakeKind: "sync" | "push";
        /**
         * InvitationIn
         * @description A new invitation.
         */
        InvitationIn: {
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /**
             * Note
             * @description For the managers only.
             * @default
             */
            note: string;
        };
        /**
         * InvitationOut
         * @description An open invitation.
         */
        InvitationOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Note */
            note: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /**
         * InvitedToOut
         * @description What an invitation offers.
         */
        InvitedToOut: {
            /** Slug */
            slug: string;
            /** Name */
            name: string;
            /** Description */
            description: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /**
         * IssueCode
         * @description Stable machine-readable validation issue codes.
         * @enum {string}
         */
        IssueCode: "bad_yaml" | "missing_frontmatter" | "missing_uuid" | "bad_uuid" | "bad_date" | "missing_date" | "unknown_field" | "bad_field_type" | "duplicate_uuid" | "uuid_mismatch" | "published_ref_not_allowed" | "content_too_large" | "missing_target" | "unknown_space" | "legacy_alias" | "legacy_signoff" | "erratum_without_target" | "bad_encoding" | "bad_erratum_type" | "erratum_missing_corrected_text" | "erratum_unknown_section_heading" | "erratum_duplicate_section" | "erratum_targets_itself" | "erratum_relationship_ignored" | "erratum_target_other_space" | "erratum_target_is_erratum" | "legacy_erratum_format" | "obsolete_kind_field";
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
         * LinkType
         * @description Outbound relationship types, named as written in frontmatter.
         * @enum {string}
         */
        LinkType: "updates" | "obsoletes" | "corrects";
        /**
         * ManagedSourceOut
         * @description A source as its managers see it.
         */
        ManagedSourceOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Space */
            space: string;
            /** Name */
            name: string;
            /**
             * Adapter
             * @description `git`, `gitlab` or `folder`.
             */
            adapter: string;
            activity: components["schemas"]["SyncActivity"];
            /**
             * Waiting For Runner
             * @description A sync has been waiting for minutes: probably no runner can read this source.
             */
            waiting_for_runner: boolean;
            /** Last Attempt At */
            last_attempt_at: string | null;
            /** Last Success At */
            last_success_at: string | null;
            /** @description `partial`: the source was read, with problems. */
            last_status: components["schemas"]["SyncStatus"];
            /**
             * Problems
             * @description Null unless the caller manages the space.
             */
            problems: components["schemas"]["SourceProblemOut"][] | null;
            /** Stale */
            stale: boolean;
            /** Not Indexed Count */
            not_indexed_count: number;
            /** Settings */
            settings: {
                [key: string]: unknown;
            };
            credential: components["schemas"]["CredentialOut"];
            /** Runner Id */
            runner_id: string | null;
            /** Interval Seconds */
            interval_seconds: number;
        };
        /**
         * ManagerIn
         * @description The person who becomes a manager.
         */
        ManagerIn: {
            /** User Id */
            user_id: string;
            /** Display Name */
            display_name: string;
        };
        /**
         * MeOut
         * @description The caller, signed in or anonymous, and what they may do.
         */
        MeOut: {
            /**
             * Signed In
             * @description False for an anonymous caller: no identity, no roles, and only the public spaces.
             */
            signed_in: boolean;
            /**
             * Id
             * @description Adriano's own id of the user; null when not signed in.
             */
            id: string | null;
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
             * Is Admin
             * @description Whether the caller runs the instance: manages the shared runners and appoints managers.
             */
            is_admin: boolean;
            /** May Create Spaces */
            may_create_spaces: boolean;
            /**
             * Spaces
             * @description Every space the caller sees, by short name.
             */
            spaces: components["schemas"]["SpaceOut"][];
        };
        /**
         * MemberOut
         * @description A person in a space.
         */
        MemberOut: {
            /** User Id */
            user_id: string;
            /** Display Name */
            display_name: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /**
             * Joined At
             * Format: date-time
             */
            joined_at: string;
        };
        /**
         * MetadataOut
         * @description Identity and authored metadata of one record.
         */
        MetadataOut: {
            /** Space */
            space: string;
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
         * NameIn
         * @description The name of a new push token or runner.
         */
        NameIn: {
            /** Name */
            name: string;
        };
        /**
         * NewInvitationOut
         * @description A new invitation with its secret, which can't be read again.
         */
        NewInvitationOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Note */
            note: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /** Token */
            token: string;
            /**
             * Path
             * @description The page of the web UI to send around.
             */
            path: string;
        };
        /**
         * NewPushTokenOut
         * @description A new push token with its value, which can't be read again.
         */
        NewPushTokenOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Used At */
            last_used_at: string | null;
            /** Token */
            token: string;
        };
        /**
         * NewRunnerOut
         * @description A new runner with its token, which can't be read again.
         */
        NewRunnerOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Shared
             * @description Whether it works for every space.
             */
            shared: boolean;
            /**
             * Built In
             * @description Whether it is part of Adriano.
             */
            built_in: boolean;
            /**
             * Online
             * @description Whether it asked for work lately.
             */
            online: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Seen At */
            last_seen_at: string | null;
            /** Adapters */
            adapters: string[];
            /**
             * Hosts
             * @description Servers it may read from.
             */
            hosts: string[];
            /** Folders */
            folders: string[];
            /**
             * Credentials
             * @description Names of access tokens.
             */
            credentials: string[];
            /** Token */
            token: string;
        };
        /**
         * NoCredentialIn
         * @description The source can be read without an access token.
         */
        NoCredentialIn: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "none";
        };
        /**
         * NotIndexedDetailOut
         * @description A not-indexed entry with the content intake rejected.
         */
        NotIndexedDetailOut: {
            /** Space */
            space: string;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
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
         *     ``space`` is the space of the source.
         *     ``holder_uuid`` is set for a duplicate UUID: the ADR of that
         *     space that holds it (``/spaces/{space}/records/{holder_uuid}``).
         */
        NotIndexedItemOut: {
            /** Space */
            space: string;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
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
         *     space: the link is a placeholder with the target's space and
         *     the authored UUID only; ``target_title`` is null and ``resolved`` is
         *     false, whether or not the target exists.
         */
        OutboundLinkOut: {
            link_type: components["schemas"]["LinkType"];
            /** Target Space */
            target_space: string;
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
         * @description What a person or role may do in a space.
         * @enum {string}
         */
        Permission: "read" | "review" | "manage";
        /**
         * PermissionsIn
         * @description The permissions to give; they replace the present ones.
         */
        PermissionsIn: {
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
        };
        /**
         * PolicySummaryOut
         * @description The approval policy of the record's space.
         */
        PolicySummaryOut: {
            /** Required */
            required: boolean;
            /** Allow Self Approval */
            allow_self_approval: boolean;
        };
        /**
         * ProvenanceOut
         * @description Where a record's content came from.
         *
         *     ``source_url`` is ``null`` at the published level: it can name a
         *     server path or an internal host, and source configuration is
         *     internal (ADR 0028).
         */
        ProvenanceOut: {
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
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
         * PushTokenOut
         * @description A push token, without its value.
         */
        PushTokenOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Used At */
            last_used_at: string | null;
        };
        /**
         * RecordDetailOut
         * @description Everything the record detail page shows.
         *
         *     At the published level (the caller sees the space only there)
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
            /** Space */
            space: string;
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
            /** Space */
            space: string;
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
         * RoleIn
         * @description A role of the identity provider and what it may do.
         */
        RoleIn: {
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
            /** Role */
            role: string;
        };
        /**
         * RoleOut
         * @description A linked role.
         */
        RoleOut: {
            /** Role */
            role: string;
            /** Permissions */
            permissions: components["schemas"]["Permission"][];
        };
        /**
         * RunnerCredentialIn
         * @description An access token that only the runner knows, by its name there.
         */
        RunnerCredentialIn: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "runner";
            /** Name */
            name: string;
        };
        /**
         * RunnerOut
         * @description A runner and what it can read.
         */
        RunnerOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Shared
             * @description Whether it works for every space.
             */
            shared: boolean;
            /**
             * Built In
             * @description Whether it is part of Adriano.
             */
            built_in: boolean;
            /**
             * Online
             * @description Whether it asked for work lately.
             */
            online: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Seen At */
            last_seen_at: string | null;
            /** Adapters */
            adapters: string[];
            /**
             * Hosts
             * @description Servers it may read from.
             */
            hosts: string[];
            /** Folders */
            folders: string[];
            /**
             * Credentials
             * @description Names of access tokens.
             */
            credentials: string[];
        };
        /**
         * SearchItemOut
         * @description One search result row.
         */
        SearchItemOut: {
            /** Space */
            space: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            /** Title */
            title: string;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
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
         *     (space, ADR UUID, state, ref), so pages are stable even when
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
            /** Space */
            space: string;
            /**
             * Adr Uuid
             * Format: uuid
             */
            adr_uuid: string;
            kind: components["schemas"]["RecordState"];
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Source */
            source: string;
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
         * SourceChangeIn
         * @description What a manager can change about a source.
         */
        SourceChangeIn: {
            /** Name */
            name: string;
            /**
             * Settings
             * @description `git`: url, ref, path. `gitlab`: url, groups, projects, ref, path. `folder`: folder, path.
             */
            settings: {
                [key: string]: unknown;
            };
            /** @description Null keeps the present one. */
            credential?: components["schemas"]["CredentialIn"] | null;
            /**
             * Runner Id
             * @description Null: any runner that can read it.
             */
            runner_id?: string | null;
            /**
             * Interval Seconds
             * @description Between two syncs.
             * @default 300
             */
            interval_seconds: number;
        };
        /**
         * SourceIn
         * @description A new source.
         */
        SourceIn: {
            /** Name */
            name: string;
            /**
             * Settings
             * @description `git`: url, ref, path. `gitlab`: url, groups, projects, ref, path. `folder`: folder, path.
             */
            settings: {
                [key: string]: unknown;
            };
            /** @description Null keeps the present one. */
            credential?: components["schemas"]["CredentialIn"] | null;
            /**
             * Runner Id
             * @description Null: any runner that can read it.
             */
            runner_id?: string | null;
            /**
             * Interval Seconds
             * @description Between two syncs.
             * @default 300
             */
            interval_seconds: number;
            /**
             * Adapter
             * @enum {string}
             */
            adapter: "git" | "gitlab" | "folder";
        };
        /**
         * SourceOrderIn
         * @description The new order of the sources.
         */
        SourceOrderIn: {
            /**
             * Order
             * @description Every source of the space once.
             */
            order: string[];
        };
        /**
         * SourceOut
         * @description How one source is doing.
         */
        SourceOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Space */
            space: string;
            /** Name */
            name: string;
            /**
             * Adapter
             * @description `git`, `gitlab` or `folder`.
             */
            adapter: string;
            activity: components["schemas"]["SyncActivity"];
            /**
             * Waiting For Runner
             * @description A sync has been waiting for minutes: probably no runner can read this source.
             */
            waiting_for_runner: boolean;
            /** Last Attempt At */
            last_attempt_at: string | null;
            /** Last Success At */
            last_success_at: string | null;
            /** @description `partial`: the source was read, with problems. */
            last_status: components["schemas"]["SyncStatus"];
            /**
             * Problems
             * @description Null unless the caller manages the space.
             */
            problems: components["schemas"]["SourceProblemOut"][] | null;
            /** Stale */
            stale: boolean;
            /** Not Indexed Count */
            not_indexed_count: number;
        };
        /**
         * SourceProblemOut
         * @description Something the latest sync found.
         */
        SourceProblemOut: {
            /** Code */
            code: string;
            /** Subject */
            subject: string;
            /** Message */
            message: string;
        };
        /**
         * SpaceChangeIn
         * @description Everything a manager can change about a space.
         */
        SpaceChangeIn: {
            /** Name */
            name: string;
            /** Description */
            description: string;
            /** Accepts Shared Runners */
            accepts_shared_runners: boolean;
            visibility: components["schemas"]["SpaceVisibility"];
            /** Approval Required */
            approval_required: boolean;
            /** Allow Self Approval */
            allow_self_approval: boolean;
        };
        /**
         * SpaceIn
         * @description A new space.
         */
        SpaceIn: {
            /**
             * Slug
             * @description 1 to 63 lower-case letters, digits and hyphens; can never be changed or used again.
             */
            slug: string;
            /** Name */
            name: string;
            /**
             * Description
             * @default
             */
            description: string;
        };
        /**
         * SpaceOut
         * @description A space the caller sees, and what they may do in it.
         */
        SpaceOut: {
            /**
             * Slug
             * @description Short name, used in every address.
             */
            slug: string;
            /** Name */
            name: string;
            /** Description */
            description: string;
            /** @description Who reads the space besides its members: nobody, everybody signed in, or everybody the published records only. */
            visibility: components["schemas"]["SpaceVisibility"];
            /** Approval Required */
            approval_required: boolean;
            /**
             * Allow Self Approval
             * @description Whether authors may decide their own work.
             */
            allow_self_approval: boolean;
            /**
             * Accepts Shared Runners
             * @description Null unless the caller manages the space.
             */
            accepts_shared_runners: boolean | null;
            /**
             * Permissions
             * @description What the caller may do; empty for a public space that the caller sees at the published level.
             */
            permissions: components["schemas"]["Permission"][];
            reviewer: components["schemas"]["ReviewerOut"];
        };
        /**
         * SpaceVisibility
         * @description Who reads a space besides the people with a permission in it.
         *
         *     - ``members``: nobody;
         *     - ``signed_in``: everyone signed in, fully;
         *     - ``public``: everyone, at the published level (ADR 0028).
         * @enum {string}
         */
        SpaceVisibility: "members" | "signed_in" | "public";
        /**
         * StoredCredentialIn
         * @description An access token that is stored encrypted.
         */
        StoredCredentialIn: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "stored";
            /** Token */
            token: string;
        };
        /**
         * SyncActivity
         * @description What happens to a source right now.
         * @enum {string}
         */
        SyncActivity: "idle" | "queued" | "running";
        /**
         * SyncStatus
         * @description How the latest finished sync of a source ended.
         * @enum {string}
         */
        SyncStatus: "never" | "ok" | "partial" | "failed";
        /**
         * TitleSource
         * @description Where the display title came from.
         * @enum {string}
         */
        TitleSource: "frontmatter" | "h1" | "filename";
        /**
         * TokenIn
         * @description The secret part of an invitation link.
         */
        TokenIn: {
            /** Token */
            token: string;
        };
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
        /** _NewToken */
        _NewToken: {
            /** Name */
            name: string;
        };
        /**
         * _Page
         * @description What the web interface needs to know about the user.
         */
        _Page: {
            /** Signed In */
            signed_in: boolean;
            /**
             * Fixed User
             * @default false
             */
            fixed_user: boolean;
            /**
             * Id
             * @default
             */
            id: string;
            /**
             * Name
             * @default
             */
            name: string;
            /**
             * Is Admin
             * @default false
             */
            is_admin: boolean;
            /** Expires At */
            expires_at?: string | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    _session_auth_session_get: {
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
                    "application/json": components["schemas"]["_Page"];
                };
            };
        };
    };
    _login_auth_login_get: {
        parameters: {
            query?: {
                return_to?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            307: {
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
    turnstile_sign_in_callback_auth_callback_get: {
        parameters: {
            query?: {
                code?: string;
                state?: string;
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
    _landing_script_auth_landing_js_get: {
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
                    "application/json": unknown;
                };
            };
        };
    };
    _logout_auth_logout_post: {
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
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    _list_tokens_auth_tokens_get: {
        parameters: {
            query?: {
                everyone?: boolean;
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
                    "application/json": {
                        [key: string]: unknown;
                    };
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
    _create_token_auth_tokens_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["_NewToken"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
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
    _delete_token_auth_tokens__token_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                token_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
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
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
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
    list_spaces_api_v1_spaces_get: {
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
                    "application/json": components["schemas"]["SpaceOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    create_space_api_v1_spaces_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SpaceIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpaceOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    get_space_api_v1_spaces__space__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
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
                    "application/json": components["schemas"]["SpaceOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    change_space_api_v1_spaces__space__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SpaceChangeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpaceOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_space_api_v1_spaces__space__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_members_api_v1_spaces__space__members_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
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
                    "application/json": components["schemas"]["MemberOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    change_member_api_v1_spaces__space__members__user_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PermissionsIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MemberOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    remove_member_api_v1_spaces__space__members__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_roles_api_v1_spaces__space__roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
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
                    "application/json": components["schemas"]["RoleOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    link_role_api_v1_spaces__space__roles_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    unlink_role_api_v1_spaces__space__roles_delete: {
        parameters: {
            query: {
                /** @description Name of the role. */
                role: string;
            };
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_invitations_api_v1_spaces__space__invitations_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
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
                    "application/json": components["schemas"]["InvitationOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    invite_api_v1_spaces__space__invitations_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InvitationIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewInvitationOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    withdraw_invitation_api_v1_spaces__space__invitations__invitation_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                invitation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    look_at_invitation_api_v1_invitations_lookup_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TokenIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["InvitedToOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    accept_invitation_api_v1_invitations_accept_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TokenIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SpaceOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    appoint_manager_api_v1_spaces__space__managers_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ManagerIn"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_space_sources_api_v1_spaces__space__sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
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
                    "application/json": components["schemas"]["ManagedSourceOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    add_source_api_v1_spaces__space__sources_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourceIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ManagedSourceOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    reorder_sources_api_v1_spaces__space__sources_order_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourceOrderIn"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    change_source_api_v1_spaces__space__sources__source_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourceChangeIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ManagedSourceOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    remove_source_api_v1_spaces__space__sources__source_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    sync_now_api_v1_spaces__space__sources__source_id__sync_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_push_tokens_api_v1_spaces__space__sources__source_id__push_tokens_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                source_id: string;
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
                    "application/json": components["schemas"]["PushTokenOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    create_push_token_api_v1_spaces__space__sources__source_id__push_tokens_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NameIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewPushTokenOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_push_token_api_v1_spaces__space__sources__source_id__push_tokens__token_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                source_id: string;
                token_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_space_runners_api_v1_spaces__space__runners_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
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
                    "application/json": components["schemas"]["RunnerOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    create_space_runner_api_v1_spaces__space__runners_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NameIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewRunnerOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_space_runner_api_v1_spaces__space__runners__runner_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Short name of the space. */
                space: string;
                runner_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_shared_runners_api_v1_runners_get: {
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
                    "application/json": components["schemas"]["RunnerOut"][];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    create_shared_runner_api_v1_runners_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NameIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NewRunnerOut"];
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    delete_shared_runner_api_v1_runners__runner_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                runner_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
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
            /** @description Error body `{detail, code, hint}`. */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    list_records_api_v1_records_get: {
        parameters: {
            query?: {
                /** @description Free text search. */
                q?: string | null;
                /** @description Only these spaces (repeatable); omitted: every space the caller can read. */
                space?: string[] | null;
                /** @description Id of the source. */
                source_id?: string | null;
                /** @description Project path. */
                project?: string | null;
                /** @description state */
                state?: components["schemas"]["RecordState"] | null;
                /** @description Only records whose current content does not satisfy the policy: pending, rejected, or changed since acceptance. */
                needs_approval?: boolean;
                /** @description Which records to return: `decision` (default), `erratum`, or `all`. Combines with every other filter. */
                record_type?: components["schemas"]["RecordTypeFilter"];
                /** @description `true`: only drafts; `false`: leave drafts out; omitted: both. Combines with every other filter. */
                draft?: boolean | null;
                /** @description Result order: `relevance` (text rank, best first), `title` (A-Z) or `recent` (content last changed, newest first). Default: `relevance` when `q` is set, else `title`; `relevance` without `q` falls back to `title`. Ties are broken by title, then space, UUID, state and ref. */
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
    get_record_api_v1_spaces__space__records__adr_uuid__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Space of the ADR. */
                space: string;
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
    get_candidate_api_v1_spaces__space__records__adr_uuid__candidates__ref__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Space of the ADR. */
                space: string;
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
    get_record_diff_api_v1_spaces__space__records__adr_uuid__diff_get: {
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
                /** @description Space of the ADR. */
                space: string;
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
                /** @description Only these spaces (repeatable); omitted: every space the caller can read. */
                space?: string[] | null;
                /** @description Id of the source. */
                source_id?: string | null;
                /** @description Project path. */
                project?: string | null;
                /** @description Only entries carrying this reason code. */
                reason?: components["schemas"]["IssueCode"] | null;
                /** @description Only entries found by a `sync` or a `push`. */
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
                /** @description Source of the location. */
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
    post_decision_api_v1_spaces__space__records__adr_uuid__decisions_post: {
        parameters: {
            query?: {
                /** @description Ref of a candidate; omitted: the published row (or, without one, the newest candidate). */
                ref?: string | null;
            };
            header?: never;
            path: {
                /** @description Space of the ADR. */
                space: string;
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
                     * @description File path inside the project (for title/date fallbacks and provenance); default `<adr_uuid>.md` in the folder of the source.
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
                     * @description File path inside the project (for title/date fallbacks and provenance); default `<adr_uuid>.md` in the folder of the source.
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
        };
    };
}
