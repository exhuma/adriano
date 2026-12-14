/** Shared fixture: the record detail of a candidate decision. */
import type { RecordDetail } from "@/types/records";

/**
 * A full-level record detail: a pending candidate the caller can
 * decide, with freshness and an empty history.
 *
 * :param overrides: Top-level fields to replace.
 * :returns: A fresh object each call, safe to mutate.
 */
export function baseDetail(overrides: Partial<RecordDetail> = {}): RecordDetail {
  return {
    metadata: {
      namespace: "platform",
      adr_uuid: "22222222-2222-2222-2222-222222222222",
      decision_date: "2024-12-24",
      decision_date_inferred: false,
      kind: "candidate",
      record_kind: "decision",
      draft: false,
      title: "Use PostgreSQL",
      title_source: "frontmatter",
      digest: "sha256-v1:abc",
      previous_digest: null,
    },
    issues: [],
    rendered_html: "<p>Body</p>",
    provenance: {
      source_id: "central",
      project: "platform",
      path: "doc/decisions/2024-12-24-use-postgres.md",
      ref: "feature/x",
      source_url: null,
      updated_at: "2026-02-03T10:00:00Z",
    },
    freshness: {
      last_attempt_at: null,
      last_success_at: "2026-01-01T00:00:00Z",
      last_status: "ok",
      stale: false,
      intake: ["poll"],
    },
    outbound_links: [],
    inbound_links: [],
    errata: [],
    errata_summary: {
      total: 0,
      verified: 0,
      reported: 0,
      rejected: 0,
      changed: 0,
      proposed: 0,
      draft: 0,
    },
    erratum: null,
    erratum_for: null,
    status: "active",
    siblings: [],
    legacy_signoff_unverified: [],
    diff_available: true,
    approval: {
      state: "pending",
      needs_approval: true,
      digest: "sha256-v1:abc",
      policy: {
        status: "configured",
        id: "global",
        version: 1,
        required: true,
        allow_self_approval: false,
      },
      history: [],
      approvable: true,
      approval_blocker: null,
      last_accepted_digest: null,
      can_decide: true,
      decide_blocked_code: null,
      decide_blocked_reason: null,
      divergence: null,
      competing_candidates: [],
      redacted: false,
    },
    ...overrides,
  };
}
