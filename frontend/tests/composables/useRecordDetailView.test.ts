/**
 * Ensure `useRecordDetailView`'s pure helpers and computeds behave
 * correctly: the decided-snackbar wording distinguishes an erratum
 * from a decision, the load-error text distinguishes "forbidden"
 * from a generic failure, the page title switches to "Erratum for
 * <target>" only once a resolved erratum's target is known (with a
 * section subtitle), and the accepted-candidate note and inbound-link
 * filters are unaffected by record kind.
 */
import { defineComponent, h, ref } from "vue";
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import { ApiError } from "@/api";
import {
  decidedSnackbarText,
  describeRecordLoadError,
  useRecordDetailView,
} from "@/composables/useRecordDetailView";
import type { RecordDetail } from "@/types/records";

function baseDetail(overrides: Partial<RecordDetail> = {}): RecordDetail {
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

/** Mount a probe component so the composable's `computed`s run
 *  inside Vue's reactivity system. */
function mountView(initial: RecordDetail | null) {
  const detail = ref<RecordDetail | null>(initial);
  let view!: ReturnType<typeof useRecordDetailView>;
  const Probe = defineComponent({
    setup() {
      view = useRecordDetailView(detail);
      return () => h("div");
    },
  });
  mount(Probe);
  return { detail, view };
}

describe("decidedSnackbarText", () => {
  it("uses erratum wording for an erratum", () => {
    expect(decidedSnackbarText("accepted", true)).toBe("Erratum verified.");
    expect(decidedSnackbarText("rejected", true)).toBe("Erratum rejected.");
  });

  it("uses plain decision wording for a decision", () => {
    expect(decidedSnackbarText("accepted", false)).toBe("Decision recorded: accepted.");
    expect(decidedSnackbarText("rejected", false)).toBe("Decision recorded: rejected.");
  });
});

describe("describeRecordLoadError", () => {
  it("describes a forbidden error distinctly", () => {
    const error = new ApiError(403, { detail: "the 'read' permission is required" });
    expect(describeRecordLoadError(error)).toBe("the 'read' permission is required");
  });

  it("describes a generic ApiError with its status", () => {
    const error = new ApiError(500, null);
    expect(describeRecordLoadError(error)).toContain("status 500");
  });

  it("describes a non-ApiError failure generically", () => {
    expect(describeRecordLoadError(new Error("network down"))).toBe(
      "The record could not be loaded. Check your connection and try again.",
    );
  });
});

describe("useRecordDetailView page title/subtitle", () => {
  it("uses the record's own title for an ordinary decision", () => {
    const { view } = mountView(baseDetail());

    expect(view.pageTitle.value).toBe("Use PostgreSQL");
    expect(view.pageSubtitle.value).toBeNull();
  });

  it("switches to 'Erratum for <target>' once the target resolves, with a section subtitle", () => {
    const { view } = mountView(
      baseDetail({
        metadata: {
          ...baseDetail().metadata,
          record_kind: "erratum",
          title: "Erratum: Consequences",
        },
        erratum: {
          type: "technical",
          section: "Consequences",
          reported_by: null,
          reported_date: null,
          original_html: null,
          corrected_html: "<p>fixed</p>",
          notes_html: null,
        },
        erratum_for: {
          namespace: "platform",
          uuid: "33333333-3333-3333-3333-333333333333",
          title: "Use PostgreSQL",
          resolved: true,
        },
      }),
    );

    expect(view.pageTitle.value).toBe("Erratum for Use PostgreSQL");
    expect(view.pageSubtitle.value).toBe("Section: Consequences");
  });

  it("keeps the erratum's own stored title when the target is unresolved", () => {
    const { view } = mountView(
      baseDetail({
        metadata: {
          ...baseDetail().metadata,
          record_kind: "erratum",
          title: "Erratum: orphaned",
        },
        erratum_for: {
          namespace: "platform",
          uuid: "33333333-3333-3333-3333-333333333333",
          title: null,
          resolved: false,
        },
      }),
    );

    expect(view.pageTitle.value).toBe("Erratum: orphaned");
    expect(view.pageSubtitle.value).toBeNull();
  });
});

describe("useRecordDetailView accepted-candidate note and link filters", () => {
  it("flags an accepted candidate regardless of record kind", () => {
    const { view } = mountView(
      baseDetail({
        metadata: { ...baseDetail().metadata, kind: "candidate", record_kind: "erratum" },
        approval: { ...baseDetail().approval, state: "accepted" },
      }),
    );

    expect(view.showAcceptedCandidateNote.value).toBe(true);
  });

  it("filters inbound links into obsoleted/updated buckets", () => {
    const { view } = mountView(
      baseDetail({
        inbound_links: [
          { link_type: "obsoleted_by", source_namespace: "platform", restricted: false, source_uuid: "aaa", source_title: "Use gRPC", draft: false },
          { link_type: "updated_by", source_namespace: "platform", restricted: false, source_uuid: "bbb", source_title: "Use PostgreSQL v2", draft: false },
        ],
      }),
    );

    expect(view.obsoletedByLinks.value).toHaveLength(1);
    expect(view.updatedByLinks.value).toHaveLength(1);
    expect(view.obsoletedByLinks.value[0].source_uuid).toBe("aaa");
    expect(view.updatedByLinks.value[0].source_uuid).toBe("bbb");
  });

  it("keeps a draft's link out of the lifecycle notice and in the sidebar", () => {
    const draftLink = {
      link_type: "obsoleted_by" as const,
      source_namespace: "platform",
      restricted: false,
      source_uuid: "ccc",
      source_title: "Use CockroachDB",
      draft: true,
    };
    const { view } = mountView(
      baseDetail({
        status: "obsoleted",
        inbound_links: [
          { link_type: "obsoleted_by", source_namespace: "platform", restricted: false, source_uuid: "aaa", source_title: "Use gRPC", draft: false },
          draftLink,
        ],
      }),
    );

    expect(view.obsoletedByLinks.value.map((l) => l.source_uuid)).toEqual(["aaa"]);
    expect(view.sidebarInboundLinks.value).toEqual([draftLink]);
  });
});

describe("useRecordDetailView chip visibility (R-05) and errata link (R-04)", () => {
  it("hides the record-kind chip for a published record (the default)", () => {
    const { view } = mountView(
      baseDetail({ metadata: { ...baseDetail().metadata, kind: "published" } }),
    );

    expect(view.recordKindLabel.value).toBeNull();
  });

  it("shows the candidate chip for a candidate record", () => {
    const { view } = mountView(baseDetail());

    expect(view.recordKindLabel.value?.text).toContain("Candidate");
  });

  it("hides the record-type chip for a plain decision (the default)", () => {
    const { view } = mountView(baseDetail());

    expect(view.recordTypeLabel.value).toBeNull();
  });

  it("shows the erratum chip for an erratum", () => {
    const { view } = mountView(
      baseDetail({ metadata: { ...baseDetail().metadata, record_kind: "erratum" } }),
    );

    expect(view.recordTypeLabel.value?.text).toBe("Erratum");
  });

  it("builds the header's errata link text from the published count", () => {
    const { view } = mountView(
      baseDetail({
        errata_summary: {
          total: 2,
          verified: 1,
          reported: 1,
          rejected: 0,
          changed: 0,
          proposed: 0,
          draft: 0,
        },
      }),
    );

    expect(view.errataLinkText.value).toBe("2 errata");
  });

  it("is null when the decision has no errata at all", () => {
    const { view } = mountView(baseDetail());

    expect(view.errataLinkText.value).toBeNull();
  });
});

describe("useRecordDetailView diff visibility", () => {
  function withPrevious(diffAvailable: boolean): RecordDetail {
    const detail = baseDetail();
    detail.metadata.previous_digest = "sha256-v1:old";
    detail.diff_available = diffAvailable;
    return detail;
  }

  it("shows the diff when there is a revision to compare and the caller may", () => {
    const { view } = mountView(withPrevious(true));

    expect(view.comparable.value).toBe(true);
    expect(view.showDiff.value).toBe(true);
  });

  it("hides the diff, but keeps it comparable, when the caller may not compare", () => {
    const { view } = mountView(withPrevious(false));

    expect(view.comparable.value).toBe(true);
    expect(view.showDiff.value).toBe(false);
  });

  it("hides the diff when there is nothing to compare, whoever asks", () => {
    const detail = baseDetail();
    detail.diff_available = true;
    const { view } = mountView(detail);

    expect(view.comparable.value).toBe(false);
    expect(view.showDiff.value).toBe(false);
  });

  it("shows no freshness banner without freshness", () => {
    const detail = baseDetail();
    detail.metadata.kind = "published";
    detail.freshness = null;
    const { view } = mountView(detail);

    expect(view.freshnessBanner.value).toBeNull();
  });
});
