Invariants
==========

These rules must hold at all times.
A change that breaks one is a design change, not a bug fix,
and needs a new entry in :doc:`decisions/index`.
Each rule names where it is enforced and which tests pin it;
test paths are relative to ``backend/tests`` unless they start with
``frontend/``.

Sources and intake
------------------

Reads never call a source
   Browse, search, detail, diff, facets, sources and ``/me`` read only
   PostgreSQL.
   Source adapters are opened only through
   ``SourceBinding.open_adapter``, which only :mod:`app.services.polling`
   calls.
   The web loads the catalog without openers, so it cannot open one,
   and a runner keeps only its own namespace's.

   *Tests:* ``routers/test_no_adapter_calls.py``
   (``test_every_read_route_never_constructs_an_adapter`` patches every
   adapter constructor to raise),
   ``routers/approval/test_candidates.py``
   (``test_intake_decisions_and_diff_never_open_an_adapter``),
   ``services/test_no_openers.py``
   (``test_runner_catalog_holds_its_openers_only_and_no_push_token``,
   ``test_collection_refuses_a_binding_without_an_opener``).

Push never writes a published row
   :mod:`app.services.intake` always ingests as ``RecordState.CANDIDATE``
   and refuses the literal ``published_ref``.
   ``kind`` is part of the primary key and the unique index of
   published rows is partial, so an upsert of one kind cannot hit a
   row of the other.

   *Tests:* ``test_candidate_never_overwrites_published``,
   ``test_published_ref_is_refused``
   (``routers/approval/test_candidates.py``),
   ``test_published_uuid_is_unique_across_sources_and_projects``
   (``storage/test_records.py``),
   ``test_same_uuid_and_ref_are_two_candidates``
   (``storage/test_namespaces.py``).

Polling writes only published rows and never deletes candidates
   Polling ingests as ``RecordState.PUBLISHED``.
   Its deletions go through ``CatalogStore.delete_published``,
   whose SQL is restricted to ``kind = 'published'``.

   *Tests:* none dedicated; see `Not enforced by a test`_.

An incomplete listing deletes nothing
   Nothing is deleted unless the project listing was complete,
   and within a project nothing unless its document listing was
   complete.
   A failed poll (no listing, adapter not opened, write failed) keeps
   all prior content.

   *Tests:* ``test_incomplete_listings_delete_nothing``,
   ``test_complete_poll_deletes_removed_files_and_projects``
   (``services/test_polling.py``),
   ``test_missing_root_fails_the_poll_and_keeps_records``
   (``services/test_filesystem_polling.py``),
   ``test_persistent_failure_is_partial_and_deletes_nothing``,
   ``test_failed_group_listing_deletes_nothing``
   (``services/test_gitlab_polling.py``).

A problem with one project affects only that project
   A ``ProjectIssue`` (:py:obj:`app.sources.port.ProjectIssue`) keeps
   the named project's records without making the listing incomplete;
   every other project is still reconciled.

   *Tests:* ``test_lost_explicit_project_affects_only_itself``
   (``services/test_gitlab_polling.py``),
   ``test_missing_explicit_project_is_an_issue_only``
   (``sources/test_gitlab.py``).

Unchanged content is not fetched again
   Adapters compare change tokens; only documents marked changed are
   fetched.

   *Tests:* ``test_unchanged_tokens_are_not_fetched``
   (``services/test_polling.py``),
   ``test_second_poll_does_not_read_unchanged_files``,
   ``test_polls_ingest_then_skip_unchanged_branches``.

Poll and push share one ingest path
   Both call :py:obj:`app.services.ingest.prepare_document` and
   ``ingest_document``; nothing else writes record rows.

   *Tests:* ``services/test_ingest.py``.

Writes for one registration serialize
   Every write runs inside ``lock_registration``
   (a transaction-scoped advisory lock).

   *Tests:* ``storage/test_lock.py``.

Content and identity
--------------------

The digest depends only on canonical content
   :py:obj:`app.domain.hashing.content_digest` takes bytes only;
   no path, ref or registration enters it.
   The server always computes it: a client-supplied ``digest`` field is
   refused as unexpected.

   *Tests:* ``domain/test_hashing.py``,
   ``test_client_digest_is_refused``
   (``routers/approval/test_candidates.py``).

One broken file affects only itself
   :py:obj:`app.domain.records.parse_record` never raises for content
   problems; every problem becomes an issue on that record.

   *Tests:* ``domain/test_records.py``
   (``test_parse_record_never_raises``, property-based).

The namespace and the authored UUID are the only identity
   A published row is the one row of its namespace and UUID, whatever
   the source, project or path.
   A file that moves keeps its row and approvals.
   The file already indexed under a UUID keeps it: a second file of
   the same namespace with the same UUID is not indexed, and a push
   for a UUID held in another registration or project of the namespace
   is refused with 409 ``duplicate_uuid``.
   The same UUID in another namespace is another ADR; no check,
   message or status code compares UUIDs across namespaces, and a poll
   of one namespace never releases, clears or deletes anything of
   another.

   *Tests:* ``services/test_poll_identity.py``,
   ``test_renamed_project_moves_its_records``
   (``services/test_gitlab_polling.py``)
   (``test_renamed_file_keeps_its_identity``,
   ``test_move_across_projects_keeps_identity``,
   ``test_existing_holder_wins_over_a_new_file``),
   ``storage/test_records.py``
   (``test_published_uuid_is_unique_across_sources_and_projects``,
   ``test_move_keeps_first_seen_and_digest_history``),
   ``routers/approval/test_push_queue.py``
   (``test_a_uuid_held_in_another_project_is_refused_and_queued``),
   ``test_same_uuid_publishes_once_per_namespace``
   (``storage/test_namespaces.py``),
   ``test_same_uuid_in_two_namespaces_is_held_twice``,
   ``test_duplicate_is_queued_only_within_its_namespace``,
   ``test_poll_of_one_namespace_never_clears_another``,
   ``test_poll_of_one_namespace_never_releases_another_holder``
   (``services/test_poll_namespaces.py``),
   ``test_same_uuid_and_ref_push_into_each_namespace``
   (``routers/approval/test_namespaces.py``).

A registration stays in its namespace
   Storage never updates the namespace of a stored registration, and
   a sync of another namespace never takes it over.
   If ``catalog.yaml`` moves one, the sync keeps the stored namespace
   and disables it with ``namespace_changed``, and polls and pushes
   act on that effective configuration.
   An id that another namespace stores between a sync's read and its
   upsert is disabled the same way, so the scope a namespace is polled
   with holds exactly its stored registrations.
   Until a sync has succeeded nothing applied this rule, so pushes are
   refused and no runner polls (see the next rule).

   *Tests:* ``services/test_registrations_namespace.py``
   (``test_storage_never_takes_over_a_registration_of_another_namespace``,
   ``test_moved_registration_is_disabled_with_the_stored_namespace``,
   ``test_moved_registration_is_not_taken_over_by_the_new_namespace``,
   ``test_sync_freezes_an_id_another_namespace_stored_meanwhile``),
   ``test_synced_registration_keeps_its_namespace``
   (``routers/access/test_unsynced.py``).

No poll or push while the registrations are not synced
   :meth:`CatalogRuntime.intake_config
   <app.composition.CatalogRuntime.intake_config>` hands the
   configuration to pushes only after a successful sync; otherwise
   they answer 503 ``registrations_not_synced`` and change nothing.
   The next push retries a failed sync
   (:class:`~app.composition.CatalogState`): one retry at a time,
   callers that find one running answer 503 without waiting, and at
   least 30 seconds pass between attempts; the next restart retries
   it too.
   A successful retry replaces the runtime as a whole, so no request
   sees a mix of the raw and the effective configuration.
   A skipped sync (the catalog file was not loaded) is never retried.
   The web never polls: a poll request only queues a job, which needs
   no sync.
   The ingest runner and ``adriano poll`` sync their namespace before
   they poll, and poll with the scope that sync returned.

   *Tests:* ``routers/access/test_unsynced.py``
   (``test_push_is_refused_while_not_synced``,
   ``test_poll_requests_need_no_sync``,
   ``test_push_is_refused_when_the_catalog_was_not_loaded``,
   ``test_push_goes_through_once_a_retry_syncs``,
   ``test_retry_waits_30_seconds_after_each_attempt``,
   ``test_successful_retry_replaces_the_runtime``,
   ``test_skipped_sync_is_never_retried``,
   ``test_request_does_not_wait_for_a_running_retry``).

No UUID is ever invented
   A document without a valid authored UUID is not a record; it is
   listed as not indexed.

   *Tests:* ``services/test_poll_not_indexed.py``
   (``test_document_without_uuid_is_listed_not_indexed``).

The not-indexed list is cleared only by intake
   Entries disappear when a poll indexes the location, when a complete
   listing no longer has it, when the registration is removed from a
   namespace that is still configured, or, for a push entry, when a
   push or a poll indexes the same file location.
   A poll never clears a push entry for not listing it.
   There is no route or action that deletes an entry.

   *Tests:* ``services/test_poll_not_indexed.py``
   (``test_fixed_document_is_indexed_and_cleared``,
   ``test_removed_file_clears_its_entry_on_a_complete_listing``,
   ``test_poll_never_clears_push_entries``),
   ``routers/approval/test_push_queue.py``
   (``test_a_poll_clears_the_duplicate_it_now_indexes``).

Approval and audit
------------------

At most one decision per namespace, UUID and digest
   ``uq_decision_event_ns_uuid_digest``;
   the same content decided in two namespaces is two decisions;
   the insert uses ``ON CONFLICT DO NOTHING`` and a lost race becomes
   ``DecisionExistsError`` and HTTP 409 ``already_decided``.

   *Tests:* ``test_second_decision_for_digest_is_refused``
   (``storage/test_events.py``),
   ``test_deciding_twice_is_409``
   (``routers/approval/test_decisions.py``).

Decision history is append-only
   Statement-level triggers refuse ``UPDATE``, ``DELETE`` and
   ``TRUNCATE`` on ``decision_event``.
   No code path updates or deletes an event, and ingest never touches
   the table.

   *Tests:* ``test_decision_events_are_append_only``
   (``storage/test_events.py``),
   ``test_history_survives_a_new_app_and_is_append_only``
   (``routers/approval/test_decisions.py``).

Each namespace is decided under its own policy
   The policy of a record is the policy of its namespace.
   Every decision records its namespace, and the policy id and version
   it was taken under.

   *Tests:* ``routers/approval/test_namespace_policies.py``
   (``test_reviewer_of_one_namespace_cannot_decide_in_another``,
   ``test_decision_records_the_policy_of_its_namespace``),
   ``test_decisions_stay_in_their_namespace``
   (``routers/approval/test_namespaces.py``).

SQL and Python agree on approval state
   ``approval_join`` mirrors :py:obj:`app.domain.approval.evaluate`,
   with the policy of each namespace.

   *Tests:* ``storage/test_approval_parity.py`` (every row, every
   policy variant, paged and unpaged).

A missing policy never means "not required"
   The loader yields ``policy_missing``; every decision is refused.

   *Tests:* ``test_missing_policy_refuses_decisions``
   (``routers/approval/test_decisions.py``),
   ``test_namespace_without_a_policy_refuses_decisions``
   (``routers/approval/test_namespace_policies.py``),
   ``test_catalog_config.py``.

Unapprovable content cannot be decided
   Invalid UTF-8 means 409 ``not_approvable``.

   *Tests:* ``test_unapprovable_records_cannot_be_decided``
   (``routers/approval/test_decisions.py``).

A draft cannot be decided
   ``draft: true`` gives the state ``draft`` before every other rule,
   and every decision is refused with 409 ``draft``,
   whatever the policy says.
   A flag that is not a boolean fails closed: the record is a draft.

   *Tests:* ``routers/approval/test_drafts.py``
   (``test_published_draft_cannot_be_decided``,
   ``test_draft_is_refused_before_the_policy_is_checked``,
   ``test_removing_the_flag_makes_the_content_decidable``),
   ``test_draft_comes_before_every_other_state``
   (``domain/test_approval.py``),
   ``test_invalid_value_makes_a_draft`` (``domain/test_drafts.py``).

The links of a draft have no effect
   A draft's ``updates`` and ``obsoletes`` are listed but never change
   the target's display status.

   *Tests:* ``test_draft_obsoletes_leaves_the_target_active``
   (``domain/test_relationships.py``),
   ``test_draft_obsoletes_is_listed_without_effect``
   (``routers/approval/test_drafts.py``).

Acceptance follows the digest, never the row
   Identical content on the published ref is accepted with its history;
   edited content is ``changed_since_acceptance``.

   *Tests:* ``routers/approval/test_lifecycle.py``
   (``test_identical_content_is_accepted_when_published``,
   ``test_edited_content_needs_new_approval_and_diffs``).

An erratum never changes its target
   Errata are decided on their own UUID and digest.

   *Tests:* ``test_published_erratum_is_reported_then_verified_then_rejected``
   (``routers/approval/test_errata.py``).

Legacy sign-off is never approval
   ``signed-off-by`` is not an input to ``evaluate``.

   *Tests:* ``test_signoff_never_implies_approval``
   (``domain/test_records.py``).

Access
------

Every API route is classified in the access matrix
   Each ``/api/v1`` route is an anonymous read route
   (``require_visible``, and ``require_comparable`` for the diff), a
   session-only route (``require_session`` or ``require_any``) or push
   intake (the push-token check), except ``/api/v1/me``: it has no
   guard and answers 200 whatever the caller sees.
   ``tests/routers/access_matrix/routes.py`` has one row per route
   with its class and what every caller gets, so a new route cannot
   be added without choosing.
   Without a session only the anonymous read routes answer, to ``GET``
   and ``HEAD``, and only with the published rows of public namespaces
   (:doc:`decisions/0028-public-namespaces`).
   ``/healthz``, ``/openapi.json``, ``/api/docs`` and the sign-in
   routes under ``/auth`` need no session and expose no record data.

   *Enforced in:* :mod:`app.auth.deps` (``require_visible``,
   ``require_session``, ``require_any``, ``require_comparable``).

   *Tests:* ``routers/test_access_matrix.py``
   (``test_every_operation_is_classified`` fails for a route without a
   class, ``test_every_classified_route_exists``,
   ``test_each_route_has_one_row``, ``test_classes_fix_the_refusals``,
   ``test_status`` pins what each route answers every caller),
   ``routers/sessions/test_cookie_auth.py``
   (``test_healthz_and_docs_stay_public``).

An anonymous caller sees only the published level of public namespaces
   A ``GET`` or ``HEAD`` without a session cookie reads the
   namespaces that are public, at the published level: published
   rows, their links and their approval outcomes.
   Candidates, Not indexed entries, registrations, source state and
   the diff stay out of reach, and a signed-in caller without a grant
   gets the same level.
   When nothing is visible, the answer is 401 for an anonymous caller
   and 403 for a signed-in one.

   *Enforced in:* :func:`app.auth.deps.get_principal` (anonymous
   caller), :func:`app.auth.access.caller_access` (the ``published``
   set), :func:`app.storage.postgres.visibility_sql.rows_visible` (in
   SQL), :func:`app.auth.deps.require_visible`.

   *Tests:* ``routers/access/public/test_public.py``
   (``test_anonymous_sees_nothing_private``,
   ``test_caller_without_grant_sees_nothing_private``,
   ``test_published_level_shows_the_published_record``),
   ``routers/test_access_matrix.py``
   (``test_no_canary_reaches_the_caller``,
   ``test_caller_who_sees_nothing``),
   ``routers/access/public/test_detail.py``
   (``test_siblings_and_errata_are_published_rows``,
   ``test_freshness_is_internal_at_the_published_level``,
   ``test_source_location_is_internal_at_the_published_level``),
   ``test_config_access.py``
   (``test_public_in_top_level_block_is_an_error``).

Session-only routes refuse anonymous callers first
   The sources list, poll jobs and runners, Not indexed (list and
   entry) and ``POST .../decisions`` answer an anonymous caller 401
   before anything else, whatever the namespace in the path, and a
   caller with no grant on a public namespace cannot decide there.
   A request with an unknown cookie and without the CSRF header is
   403 ``csrf_failed``: the CSRF check comes before the session lookup.

   *Enforced in:* :func:`app.auth.deps.require_session` and
   :func:`~app.auth.deps.require_any` (``require_any`` calls
   ``require_session`` first), :func:`app.auth.deps.get_principal`
   (CSRF check, then session).

   *Tests:* ``routers/access/public/test_public.py``
   (``test_session_only_routes_refuse_anonymous``,
   ``test_session_only_reads_refuse_caller_without_grant``,
   ``test_caller_without_grant_cannot_decide_a_public_record``,
   ``test_reader_elsewhere_cannot_decide_a_public_record``),
   ``routers/test_access_matrix.py``
   (``test_bare_requests_need_a_session``),
   ``routers/sessions/test_csrf.py``
   (``test_unsafe_api_requests_without_csrf_header_are_403``).

Decision actors and comments never leave SQL at the published level
   At the published level the decision events of a public namespace
   come back with ``actor_*``, ``comment`` and ``provenance`` as SQL
   ``NULL``, selected through a ``CASE`` on full visibility, not
   blanked in Python.
   The outcome stays, so the approval state is the same as for
   readers; the decisions of an ADR that is only proposed stay hidden.
   The policy summary names no reviewer.

   *Enforced in:* :mod:`app.storage.postgres.events`,
   :func:`app.storage.postgres.visibility_sql.shown_if` and
   :func:`~app.storage.postgres.visibility_sql.decisions_visible`,
   :mod:`app.services.approval_view`.

   *Tests:* ``storage/test_decision_redaction.py``
   (``test_published_level_receives_null_reviewer_columns``,
   ``test_published_level_keeps_the_outcome``,
   ``test_redaction_follows_the_level_of_each_namespace``,
   ``test_published_level_hides_decisions_of_proposed_adrs``),
   ``routers/access/public/test_approval.py``
   (``test_published_level_gets_the_outcome_without_who``,
   ``test_published_level_names_no_reviewer``,
   ``test_reader_sees_who_decided_and_why``,
   ``test_search_shows_the_outcome_of_a_public_record``).

API responses are never cached
   Every response under ``/api/`` and ``/auth/``, errors included,
   carries ``Cache-Control: no-store`` and ``Vary: Cookie``, because
   one address answers by cookie.
   A NUL character in a path or query parameter is refused with 422
   ``invalid_parameter`` inside that middleware, so even that answer
   carries them.

   *Enforced in:* :class:`app.http_headers.CacheHeadersMiddleware`,
   :class:`app.nul_bytes.NulBytesMiddleware`.

   *Tests:* ``test_http_headers.py``
   (``test_api_and_auth_answers_are_never_stored``,
   ``test_private_answer_is_never_stored``,
   ``test_other_paths_keep_their_headers``),
   ``routers/test_access_matrix.py``
   (``test_answers_are_never_cached`` for every route and caller),
   ``routers/test_nul_bytes.py``
   (``test_nul_is_an_invalid_parameter``).

Read never implies review
   Eligibility comes from the policy of the namespace only; deciding
   needs ``read`` as well.

   *Tests:* ``test_reader_is_not_eligible``
   (``routers/approval/test_decisions.py``).

Nothing is visible without a grant on its namespace
   Except the published rows of a public namespace.
   Every read of the storage port takes a required ``visibility``
   and filters by it in SQL.
   A guard test checks the signature of every port method; an
   exempt read is listed with its reason.

   *Tests:* ``storage/test_port_visibility_guard.py``
   (``test_port_method_is_guarded``), ``storage/test_visibility.py``
   (``test_hidden_namespace_reveals_nothing``),
   ``auth/test_access.py``.

Anything hidden answers 404, like an unknown object
   A record, candidate, diff, decision target, registration or Not
   indexed entry in a namespace the caller cannot read, and an unknown
   namespace, answer with the same code and body as one that does not
   exist.
   An anonymous caller's 404 carries the same hint, "sign in to see
   more", for both; a signed-in caller's has none.
   The access matrix requests every route as the reader of one
   namespace and checks that no answer contains a canary of another
   (``test_every_operation_is_classified`` keeps its table complete).

   *Tests:* ``routers/access/test_records.py``
   (``test_reader_of_a_sees_nothing_of_b``,
   ``test_hidden_record_is_an_unknown_record``,
   ``test_hidden_decision_target_is_an_unknown_record``,
   ``test_hidden_not_indexed_entry_is_an_unknown_entry``),
   ``test_unknown_namespace_answers_like_an_unknown_record``
   (``routers/approval/test_namespaces.py``),
   ``routers/test_access_matrix.py``
   (``test_no_canary_reaches_the_caller``,
   ``test_hidden_404_is_an_unknown_404``,
   ``test_only_anonymous_404s_say_to_sign_in``),
   ``routers/access/public/test_not_found.py``
   (``test_anonymous_404_says_to_sign_in``,
   ``test_signed_in_404_has_no_hint``),
   ``test_errors.py``
   (``test_hidden_object_tells_anonymous_callers_to_sign_in``).

A hidden linker reveals only its namespace
   A hidden ADR in a configured namespace that updates or obsoletes a
   visible one still changes the visible one's status, but leaves the
   database redacted: its namespace, its link type and its draft flag
   only.
   A linker in a namespace that is no longer configured changes
   nothing (see the next rule).
   Links into an unreadable namespace are placeholders, never
   resolved and never reported missing.
   A dormant (draft) link from a hidden namespace is not listed.

   *Tests:* ``storage/test_visibility.py``
   (``test_hidden_linkers_are_redacted``,
   ``test_redacted_linker_is_never_a_link_target``,
   ``test_hidden_links_do_not_reveal_uuid_order``),
   ``routers/access/test_records.py``
   (``test_links_with_b_are_placeholders``),
   ``routers/access/test_links.py``
   (``test_dormant_link_from_b``,
   ``test_missing_target_only_in_readable_namespaces``).

A removed namespace affects no reader
   Rows of a namespace that is no longer in ``catalog.yaml`` stay in
   the database but are invisible to everyone, administrators
   included.
   No sync or poll touches them.
   Its linkers neither change a display status nor show as
   placeholders
   (:meth:`LinkScope.admits
   <app.domain.relationships.LinkScope.admits>`).

   *Tests:* ``test_hidden_link_from_an_unconfigured_namespace_is_ignored``
   (``domain/test_relationships.py``),
   ``test_linker_in_a_removed_namespace_changes_nothing``
   (``routers/access/test_links.py``),
   ``test_removed_namespace_survives_sync_and_poll``
   (``services/test_poll_namespaces.py``),
   ``test_removed_namespace_keeps_its_entries``
   (``services/test_poll_not_indexed.py``).

A link never reveals which namespaces exist
   A link into any namespace the reader cannot read is a placeholder,
   whether that namespace is configured or not, and the two look
   alike.
   ``unknown_namespace`` is reported only to a reader of every
   configured namespace, who knows the list anyway
   (:class:`~app.domain.relationships.LinkScope`); the published
   level does not count as reading.
   At the published level the placeholder of an inbound hidden link
   carries no namespace, though it keeps its link type and effect;
   an outbound one keeps the target namespace, which the published
   document names itself.

   *Tests:* ``domain/test_relationships.py``
   (``test_link_to_an_unknown_namespace_is_flagged``,
   ``test_unknown_namespace_looks_hidden_to_a_reader_of_some``),
   ``routers/access/test_links.py``
   (``test_unknown_namespace_is_a_read_time_issue``,
   ``test_reader_of_a_cannot_tell_unknown_from_hidden_namespaces``),
   ``routers/access/public/test_unknown_namespace.py``
   (``test_published_level_never_learns_of_an_unknown_namespace``,
   ``test_full_reader_of_every_namespace_gets_the_issue``),
   ``routers/access/public/test_detail.py``
   (``test_published_level_names_no_linker_namespace``,
   ``test_reader_of_a_gets_no_namespace_of_b_at_the_published_level``,
   ``test_outbound_placeholder_keeps_the_target_namespace``).

Operate does not imply read
   An operator sees the sources of their namespace and its problem
   details, but no records, and cannot decide.

   *Tests:* ``routers/access/test_sources.py``
   (``test_operator_cannot_read_records``,
   ``test_operator_cannot_decide``,
   ``test_reader_sees_sources_without_errors``).

Push tokens only write candidates
   A push token grants nothing beyond an anonymous caller: user routes
   ignore the ``Authorization`` header.
   Intake accepts nothing but a push token, never a session.

   *Tests:* ``routers/approval/test_candidates.py``
   (``test_push_token_cannot_read``,
   ``test_push_token_signs_nobody_in``,
   ``test_session_cookie_is_refused_as_push_token``,
   ``test_session_alone_cannot_push``),
   ``routers/access/public/test_public.py``
   (``test_push_token_grants_nothing_beyond_anonymous``).

The dev bypass needs both gates, and never reaches production builds
   See :doc:`security`.

   *Tests:* ``routers/sessions/test_cookie_auth.py``
   (``test_bearer_token_is_ignored_on_user_routes``,
   ``test_dev_session_is_refused_once_dev_auth_is_off``,
   ``test_dev_router_is_absent_when_disabled``,
   ``test_dev_router_needs_the_secret``),
   ``routers/test_dev_roles.py``,
   ``frontend/scripts/check-no-dev-auth.sh`` (run by the frontend
   ``build`` script).

Rendered Markdown is sanitized before storage
   :py:obj:`app.services.ingest.render_markdown` passes every body through
   nh3; the frontend renders only that field with ``v-html``.

   *Tests:* ``services/test_ingest.py``
   (``test_render_markdown_sanitizes_html``,
   ``test_prepare_document_renders_sanitized_erratum_sections``).

Secrets are never logged or stored
   Tokens are referenced by env var name and held as secret strings.

   *Tests:* ``test_secrets_never_reach_storage_messages_or_logs``
   (``test_catalog_config.py``),
   ``test_token_never_appears_in_logs_or_problems``
   (``services/test_gitlab_polling.py``),
   ``test_intake_runs_are_recorded_without_the_token``
   (``routers/approval/test_candidates.py``).

Not enforced by a test
----------------------

The domain package is pure
   :mod:`app.domain` must not import FastAPI, SQLAlchemy, httpx or do
   file or network I/O (its only third-party import is PyYAML).
   No lint rule or test checks this today; it is kept by review.

Polling never deletes candidates
   Guaranteed by the ``kind`` filter in
   :py:obj:`app.storage.postgres.records.delete_published`,
   but no test polls a registration that also holds candidates and
   checks they survive a reconciling poll.
