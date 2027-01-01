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

The web never reads a source
   Browse, search, detail, diff, facets, sources and ``/me`` read only
   PostgreSQL.
   Only runners read sources, and push intake does not ask the server
   of a source either.

   *Tests:* none dedicated; see `Not enforced by a test`_.

Push never writes a published row
   :mod:`app.services.intake` always ingests as ``RecordState.CANDIDATE``
   and refuses the branch that the source names.
   ``kind`` is part of the primary key and the unique index of
   published rows is partial, so an upsert of one kind cannot hit a
   row of the other.

   *Tests:* ``test_candidate_never_overwrites_published``,
   ``test_published_ref_is_refused``
   (``routers/approval/test_candidates.py``),
   ``test_published_uuid_is_unique_across_sources_and_projects``
   (``storage/test_records.py``),
   ``test_same_uuid_and_ref_are_two_candidates``
   (``storage/test_spaces.py``).

A sync writes only published rows and never touches candidates
   A sync ingests as ``RecordState.PUBLISHED``.
   Its deletions go through ``CatalogStore.delete_published``,
   whose SQL is restricted to ``kind = 'published'``.

   *Tests:* ``test_a_sync_leaves_candidates_and_other_sources_alone``
   (``routers/test_sync.py``).

A source that can't be read deletes nothing
   A failed sync never reaches Adriano, and a project that could not be
   read keeps its former files.

   *Tests:* ``test_a_project_that_was_not_read_keeps_its_records``,
   ``test_delivered_files_count_when_the_sync_has_ended``
   (``routers/test_sync.py``).

A sync is one transaction
   The new files and the records made from them appear together, or not
   at all.

   *Tests:* ``test_delivered_files_count_when_the_sync_has_ended``
   (``routers/test_sync.py``).

Unchanged content is not processed again
   A file whose content, link, author and ref are unchanged is skipped.

   *Tests:* ``test_unchanged_files_are_not_processed_again``
   (``routers/test_sync.py``).

Sync and push share one ingest path
   Both call :py:obj:`app.services.ingest.prepare_document` and
   ``ingest_document``; nothing else writes record rows.

   *Tests:* ``services/test_ingest.py``.

Writes in one space serialize
   Every sync and every push holds ``CatalogStore.lock_space``
   (a transaction-scoped advisory lock).

   *Tests:* ``test_published_lock_is_per_space``
   (``storage/test_spaces.py``).

Content and identity
--------------------

The digest depends only on canonical content
   :py:obj:`app.domain.hashing.content_digest` takes bytes only;
   no path, ref or source enters it.
   The server always computes it: a client-supplied ``digest`` field is
   refused as unexpected.

   *Tests:* ``domain/test_hashing.py``,
   ``test_client_digest_is_refused``
   (``routers/approval/test_candidates.py``).

One broken file affects only itself
   :py:obj:`app.domain.records.parse_record` never raises for content
   problems; every problem becomes an issue on that record.
   A document that fails anyway is reported, and the sync goes on.

   *Tests:* ``domain/test_records.py``
   (``test_parse_record_never_raises``, property-based),
   ``test_a_failing_document_does_not_stop_the_others``
   (``routers/test_sync.py``).

The space and the authored UUID are the only identity
   A published row is the one row of its space and UUID, whatever
   the source, project or path.
   A file that moves keeps its row and approvals.
   The file already indexed under a UUID keeps it: a second file of
   the same space with the same UUID is not indexed, and a push
   for a UUID held in another source or project of the space
   is refused with 409 ``duplicate_uuid``.
   The same UUID in another space is another ADR; no check,
   message or status code compares UUIDs across spaces, and a sync
   of one space never releases, clears or deletes anything of
   another.

   *Tests:* ``routers/test_sync.py``
   (``test_a_moved_file_keeps_its_approval``,
   ``test_the_indexed_file_keeps_its_uuid``,
   ``test_the_first_of_two_new_files_gets_the_uuid``,
   ``test_a_holder_that_changes_its_uuid_releases_the_old_one``,
   ``test_a_waiting_file_of_another_source_takes_over``),
   ``storage/test_records.py``
   (``test_published_uuid_is_unique_across_sources_and_projects``,
   ``test_move_keeps_first_seen_and_digest_history``),
   ``routers/approval/test_push_queue.py``
   (``test_a_uuid_held_in_another_project_is_refused_and_queued``),
   ``test_same_uuid_publishes_once_per_space``
   (``storage/test_spaces.py``),
   ``test_same_uuid_and_ref_push_into_each_space``
   (``routers/approval/test_spaces.py``).

No UUID is ever invented
   A document without a valid authored UUID is not a record; it is
   listed as not indexed.

   *Tests:* ``test_the_not_indexed_list_follows_the_files``
   (``routers/test_sync.py``).

The not-indexed list is cleared only by intake
   Entries disappear when a sync indexes the location, when the file is
   gone from its source, when the source is removed, or, for a push
   entry, when a push or a sync indexes the same file location.
   A sync never clears a push entry for not finding the file.
   There is no route or action that deletes an entry.

   *Tests:* ``test_the_not_indexed_list_follows_the_files``
   (``routers/test_sync.py``),
   ``routers/approval/test_push_queue.py``
   (``test_a_sync_keeps_push_entries_it_does_not_list``,
   ``test_a_sync_clears_the_duplicate_it_now_indexes``).

Approval and audit
------------------

At most one decision per space, UUID and digest
   ``uq_decision_event_space_uuid_digest``;
   the same content decided in two spaces is two decisions;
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
   Decisions outlive their source, and a space with decisions can't be
   deleted (a foreign key refuses it).

   *Tests:* ``test_decision_events_are_append_only``
   (``storage/test_events.py``),
   ``test_history_is_append_only``
   (``routers/approval/test_decisions.py``),
   ``test_a_space_with_verdicts_is_never_deleted``,
   ``test_verdicts_outlive_the_source_and_apply_again``
   (``routers/test_management.py``).

Each space is decided under its own settings
   Who may decide, whether approval is required and whether authors may
   decide their own work are settings of the record's space.

   *Tests:* ``routers/approval/test_space_policies.py``
   (``test_reviewer_of_one_space_cannot_decide_in_another``,
   ``test_self_approval_follows_the_policy_of_the_space``),
   ``test_decisions_stay_in_their_space``
   (``routers/approval/test_spaces.py``).

SQL and Python agree on approval state
   ``approval_join`` mirrors :py:obj:`app.domain.approval.evaluate`,
   with the settings of each space.

   *Tests:* ``storage/test_approval_parity.py`` (every row, every
   variant of the settings, paged and unpaged).

Unapprovable content cannot be decided
   Invalid UTF-8 means 409 ``not_approvable``.

   *Tests:* ``test_unapprovable_records_cannot_be_decided``
   (``routers/approval/test_decisions.py``).

A draft cannot be decided
   ``draft: true`` gives the state ``draft`` before every other rule,
   and every decision is refused with 409 ``draft``,
   whatever the settings of the space say.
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

Links from another space have no effect
   An ``updates`` or ``obsoletes`` from another space is listed but
   never changes the target's display status, hidden or not.

   *Tests:* ``test_links_from_another_space_do_not_change_the_status``,
   ``test_hidden_link_is_restricted_and_has_no_effect``
   (``domain/test_relationships.py``).

Only an administrator opens a space
   A manager who is no administrator can close a space, but not let
   others than its people read it.

   *Tests:* ``test_only_admins_open_a_space_to_others``
   (``routers/test_management.py``).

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
   session-only route (``require_session`` or ``require_any``), a
   person-only route (``require_person``) or push
   intake (the push-token check), except ``/api/v1/me``: it has no
   guard and answers 200 whatever the caller sees.
   ``tests/routers/access_matrix/routes.py`` has one row per route
   with its class and what every caller gets, so a new route cannot
   be added without choosing.
   Without a session only the anonymous read routes answer, to ``GET``
   and ``HEAD``, and only with the published rows of public spaces
   (:doc:`decisions/0028-public-namespaces`).
   ``/healthz``, ``/openapi.json``, ``/api/docs`` and the sign-in
   routes under ``/auth`` need no session and expose no record data.

   *Enforced in:* :mod:`app.auth.deps` (``require_visible``,
   ``require_session``, ``require_person``, ``require_any``,
   ``require_comparable``).

   *Tests:* ``routers/test_access_matrix.py``
   (``test_every_operation_is_classified`` fails for a route without a
   class, ``test_every_classified_route_exists``,
   ``test_each_route_has_one_row``, ``test_classes_fix_the_refusals``,
   ``test_status`` pins what each route answers every caller).

An anonymous caller sees only the published level of public spaces
   A ``GET`` or ``HEAD`` without a cookie or token reads the
   spaces that are public, at the published level: published
   rows, their links and their approval outcomes.
   Candidates, Not indexed entries, sources, source state and
   the diff stay out of reach, and a signed-in caller without a permission
   gets the same level.
   When nothing is visible, the answer is 401 for an anonymous caller
   and 403 for a signed-in one.

   *Enforced in:* :func:`app.auth.deps.get_caller` (anonymous
   caller), :func:`app.auth.access.space_access` (no permissions in a
   public space), :func:`app.storage.postgres.visibility_sql.rows_visible` (in
   SQL), :func:`app.auth.deps.require_visible`.

   *Tests:* ``routers/access/public/test_public.py``
   (``test_published_level_shows_the_published_record``),
   ``routers/test_access_matrix.py``
   (``test_no_canary_reaches_the_caller``,
   ``test_caller_who_sees_nothing``),
   ``routers/access/public/test_detail.py``
   (``test_siblings_and_errata_are_published_rows``,
   ``test_freshness_is_internal_at_the_published_level``,
   ``test_source_location_is_internal_at_the_published_level``).

Session-only routes refuse anonymous callers first
   The sources list, Not indexed (list and entry),
   ``POST .../decisions`` and every route that manages something answer
   an anonymous caller 401 before anything else, whatever the space in
   the path, and a caller without a permission in a public space cannot
   decide there.
   A request with an unknown cookie and without the CSRF header is
   403 ``cross_site``: the CSRF check comes before the session lookup.

   *Enforced in:* :func:`app.auth.deps.require_session`,
   :func:`~app.auth.deps.require_person` and
   :func:`~app.auth.deps.require_any`, which calls one of the two
   first.

   *Tests:* ``routers/access/public/test_public.py``
   (``test_caller_without_grant_cannot_decide_a_public_record``,
   ``test_reader_elsewhere_cannot_decide_a_public_record``),
   ``routers/test_access_matrix.py``
   (``test_bare_requests_need_a_session``),
   ``routers/test_sign_in.py``
   (``test_a_write_without_the_csrf_header_is_refused``).

Agents never decide or change anything
   An agent reads what its owner may read.
   Recording a decision, starting a sync and everything that manages a
   space, a source or a runner answer it 403 ``forbidden``, and no
   answer tells it that it can decide.

   *Enforced in:* :func:`app.auth.deps.require_person`,
   :func:`app.auth.deps.get_caller` (``decider``).

   *Tests:* ``routers/test_sign_in.py``
   (``test_an_agent_reads_but_never_decides_or_syncs``),
   ``routers/test_access_matrix.py`` (``test_status``).

An invalid cookie or token is not an anonymous visit
   It answers 401 on every route, so the web UI can sign in again.

   *Tests:* ``routers/test_sign_in.py``
   (``test_invalid_credentials_are_not_an_anonymous_visit``).

Decision actors and comments never leave SQL at the published level
   At the published level the decision events of a public space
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
   ``test_redaction_follows_the_level_of_each_space``,
   ``test_published_level_hides_decisions_of_proposed_adrs``),
   ``routers/access/public/test_approval.py``
   (``test_published_level_gets_the_outcome_without_who``,
   ``test_reader_sees_who_decided_and_why``,
   ``test_search_shows_the_outcome_of_a_public_record``).

API responses are never cached
   Every response under ``/api/`` and ``/auth/``, errors included,
   carries ``Cache-Control: no-store`` and
   ``Vary: Cookie, Authorization``, because one address answers by
   caller.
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
   Only the permission ``review`` lets anybody decide; managing a space
   does not.

   *Tests:* ``test_reader_is_not_eligible``
   (``routers/approval/test_decisions.py``),
   ``test_only_the_review_permission_makes_a_reviewer``
   (``auth/test_access.py``).

Only managers manage, and administrators read nothing
   Everything that changes a space needs ``manage`` in it.
   An administrator of the instance manages shared runners and appoints
   managers, and sees no space because of that.

   *Tests:* ``routers/test_access_matrix.py`` (``test_status``),
   ``test_an_admin_appoints_a_manager_and_sees_nothing``
   (``routers/test_management.py``).

Nothing is visible without a permission in its space
   Except in a space that is open to everybody signed in, and the
   published rows of a public one.
   Every read of the storage port takes a required ``visibility``
   and filters by it in SQL.
   A guard test checks the signature of every port method; an
   exempt read is listed with its reason.

   *Tests:* ``storage/test_port_visibility_guard.py``
   (``test_port_method_is_guarded``), ``storage/test_visibility.py``
   (``test_hidden_space_reveals_nothing``),
   ``auth/test_access.py``.

Anything hidden answers 404, like an unknown object
   A record, candidate, diff, decision target, source or Not
   indexed entry in a space the caller cannot read, and an unknown
   space, answer with the same code and body as one that does not
   exist.
   An anonymous caller's 404 carries the same hint, "sign in to see
   more", for both; a signed-in caller's has none.
   The access matrix requests every route as the reader of one
   space and checks that no answer contains a canary of another
   (``test_every_operation_is_classified`` keeps its table complete).

   *Tests:* ``routers/access/test_records.py``
   (``test_reader_of_a_sees_nothing_of_b``,
   ``test_hidden_decision_target_is_an_unknown_record``,
   ``test_hidden_not_indexed_entry_is_an_unknown_entry``),
   ``test_unknown_space_answers_like_an_unknown_record``
   (``routers/approval/test_spaces.py``),
   ``routers/test_access_matrix.py``
   (``test_no_canary_reaches_the_caller``,
   ``test_hidden_404_is_an_unknown_404``,
   ``test_only_anonymous_404s_say_to_sign_in``),
   ``routers/access/public/test_not_found.py``
   (``test_not_found_body_has_a_hint_for_anonymous_callers_only``),
   ``test_errors.py``
   (``test_hidden_object_tells_anonymous_callers_to_sign_in``).

A hidden linker reveals only its space
   A hidden ADR that updates or obsoletes a
   visible one is listed there, but leaves the
   database redacted: its space, its link type and its draft flag
   only.
   Links into an unreadable space are placeholders, never
   resolved and never reported missing.
   A dormant (draft) link from a hidden space is not listed.

   *Tests:* ``storage/test_visibility.py``
   (``test_hidden_linkers_are_redacted``,
   ``test_redacted_linker_is_never_a_link_target``,
   ``test_hidden_links_do_not_reveal_uuid_order``),
   ``routers/access/test_records.py``
   (``test_links_with_b_are_placeholders``),
   ``routers/access/test_links.py``
   (``test_dormant_link_from_b``,
   ``test_missing_target_only_in_readable_spaces``).

A link never reveals which spaces exist
   A link into any space the reader cannot read is a placeholder,
   whether that space exists or not, and the two look
   alike.
   ``unknown_space`` is reported only to a reader of every space, who
   knows the list anyway
   (:class:`~app.domain.relationships.LinkScope`); the published level
   does not count as reading.
   At the published level the placeholder of an inbound hidden link
   carries no space, though it keeps its link type and effect;
   an outbound one keeps the target space, which the published
   document names itself.

   *Tests:* ``domain/test_relationships.py``
   (``test_link_to_an_unknown_space_is_flagged``,
   ``test_unknown_space_looks_hidden_to_a_reader_of_some``),
   ``routers/access/test_links.py``
   (``test_unknown_space_is_a_read_time_issue``,
   ``test_reader_of_a_cannot_tell_unknown_from_hidden_spaces``),
   ``routers/access/public/test_unknown_space.py``
   (``test_published_level_never_learns_of_an_unknown_space``,
   ``test_full_reader_of_every_space_gets_the_issue``),
   ``routers/access/public/test_detail.py``
   (``test_published_level_names_no_linker_space``,
   ``test_reader_of_a_gets_no_space_of_b_at_the_published_level``,
   ``test_outbound_placeholder_keeps_the_target_space``).

Only managers learn why a sync failed
   The problems of a source can name servers and paths.
   Readers get the coarse status.

   *Tests:* ``test_only_managers_see_the_problems``
   (``routers/access/test_sources.py``).

Push tokens only write candidates, into their own source
   Every other route answers 401 to a push token.
   Intake accepts nothing but a push token, never a session.

   *Tests:* ``routers/approval/test_candidates.py``
   (``test_session_cookie_is_refused_as_push_token``,
   ``test_session_alone_cannot_push``),
   ``routers/access/public/test_public.py``
   (``test_push_token_reads_nothing``),
   ``routers/test_management.py``
   (``test_a_push_token_pushes_into_its_source_only``).

The web does not start without an identity provider
   It names the settings that are missing; ``adriano serve`` checks
   them before it migrates the database.

   *Enforced in:* :func:`app.auth.sign_in.build_sign_in`.

   *Tests:* ``auth/test_sign_in_settings.py``
   (``test_a_missing_setting_is_named``).

Rendered Markdown is sanitized before storage
   :py:obj:`app.services.ingest.render_markdown` passes every body through
   nh3; the frontend renders only that field with ``v-html``.

   *Tests:* ``services/test_ingest.py``
   (``test_render_markdown_sanitizes_html``,
   ``test_prepare_document_renders_sanitized_erratum_sections``).

Secrets are never logged or stored in the clear
   Push tokens and runner tokens are stored as hashes, access tokens of
   sources encrypted with a key of their own.

   *Tests:* ``test_secrets_stay_out_of_the_representation``
   (``test_config.py``).

Not enforced by a test
----------------------

The domain package is pure
   :mod:`app.domain` must not import FastAPI, SQLAlchemy, httpx or do
   file or network I/O (its only third-party import is PyYAML).
   No lint rule or test checks this today; it is kept by review.

The web never reads a source
   Nothing in :mod:`app` but the built-in runner, a process of its own,
   opens a source.
