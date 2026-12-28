/**
 * Ensure the approval-domain view-model helpers always pair an icon
 * with text (never colour alone) and produce the exact labels
 * specified for the record detail page. Split from the former
 * `tests/utils/labels.test.ts` to mirror `src/utils/labels/approval.ts`
 * (module-code-structure-limits).
 */
import { describe, expect, it } from "vitest";

import {
  approvalDisplayLabel,
  approvalStateExplanation,
  approvalStateLabel,
  decideBlockedLabel,
  decisionActionLabel,
  divergenceLabel,
} from "@/utils/labels";
import type {
  DecideBlockedCode,
  DivergenceKind,
} from "@/types/approval";
import type { ApprovalStateCode } from "@/types/records";

import { ALL_APPROVAL_STATES } from "./approvalStates";

describe("approvalStateLabel", () => {
  it("distinguishes accepted candidates from accepted published " +
    "records", () => {
    expect(approvalStateLabel("accepted", "candidate").text).toBe(
      "Accepted — candidate",
    );
    expect(approvalStateLabel("accepted", "published").text).toBe(
      "Accepted — published",
    );
  });

  it.each([
    ["pending", "Pending approval"],
    ["rejected", "Rejected"],
    ["changed_since_acceptance", "Changed since acceptance"],
    ["not_required", "Approval not required"],
  ] as [ApprovalStateCode, string][])(
    "labels %s as %s",
    (state, expected) => {
      const label = approvalStateLabel(state, "published");
      expect(label.text).toBe(expected);
      expect(label.icon).toBeTruthy();
    },
  );

  it("every state has an icon, so status is never colour-only", () => {
    const states: ApprovalStateCode[] = [
      "not_required",
      "accepted",
      "rejected",
      "changed_since_acceptance",
      "pending",
    ];
    for (const state of states) {
      const label = approvalStateLabel(state, "published");
      expect(label.icon.length).toBeGreaterThan(0);
      expect(label.text.length).toBeGreaterThan(0);
    }
  });
});

describe("approvalStateExplanation", () => {
  it.each([
    ["rejected", "Rejected for this exact content."],
    [
      "changed_since_acceptance",
      "Changed since acceptance — the accepted version differs from the " +
        "current content.",
    ],
    ["not_required", "This space requires no approval."],
    ["accepted", "Accepted for this exact content."],
  ] as [ApprovalStateCode, string][])(
    "explains %s as %s",
    (state, expected) => {
      expect(approvalStateExplanation(state)).toBe(expected);
    },
  );

  it("every state has a non-empty explanation", () => {
    const states: ApprovalStateCode[] = [
      "not_required",
      "accepted",
      "rejected",
      "changed_since_acceptance",
      "pending",
    ];
    for (const state of states) {
      expect(
        approvalStateExplanation(state).length,
      ).toBeGreaterThan(0);
    }
  });

  it("uses erratum wording when recordKind is 'erratum'", () => {
    expect(approvalStateExplanation("pending", "erratum")).toBe(
      "This erratum is reported and awaits verification.",
    );
    expect(approvalStateExplanation("accepted", "erratum")).toBe(
      "This erratum was verified for this exact content.",
    );
    expect(approvalStateExplanation("rejected", "erratum")).toBe(
      "This erratum was rejected for this exact content.",
    );
  });

  it("overrides the explanation with the 'Blocked' reason when " +
    "not approvable", () => {
    expect(
      approvalStateExplanation("pending", "decision", false),
    ).toBe("This content can't be decided until its problems are fixed.");
  });

  it("stays the ordinary 'Awaiting review' when approvable defaults " +
    "true", () => {
    expect(approvalStateExplanation("pending")).toBe(
      "Awaiting review.",
    );
  });
});

describe("decisionActionLabel", () => {
  it("labels accepted and rejected with distinct icon+text", () => {
    expect(decisionActionLabel("accepted").text).toBe("Accepted");
    expect(decisionActionLabel("rejected").text).toBe("Rejected");
    expect(decisionActionLabel("accepted").icon).not.toBe(
      decisionActionLabel("rejected").icon,
    );
  });

  it("defaults to the plain decision wording when recordKind is " +
    "omitted", () => {
    expect(decisionActionLabel("accepted").text).toBe("Accepted");
    expect(decisionActionLabel("accepted", "decision").text).toBe(
      "Accepted",
    );
  });

  it("labels an accepted erratum 'Verified' (RFC vocabulary)", () => {
    expect(decisionActionLabel("accepted", "erratum").text).toBe(
      "Verified",
    );
  });

  it("keeps 'Rejected' for an erratum's rejected action", () => {
    expect(decisionActionLabel("rejected", "erratum").text).toBe(
      "Rejected",
    );
  });
});

describe("divergenceLabel", () => {
  it.each([
    "published_not_accepted",
    "published_differs",
  ] as DivergenceKind[])("labels %s with an icon and text", (kind) => {
    const label = divergenceLabel(kind);
    expect(label.icon.length).toBeGreaterThan(0);
    expect(label.text.length).toBeGreaterThan(0);
  });
});

describe("decideBlockedLabel", () => {
  const codes: DecideBlockedCode[] = [
    "approval_not_required",
    "not_eligible",
    "not_approvable",
    "self_approval",
    "already_decided",
    "anonymous",
    "draft",
  ];

  it.each(codes)("gives a non-empty message for every code: %s", (code) => {
    expect(decideBlockedLabel(code)?.length).toBeGreaterThan(0);
  });

  it("gives the reader-facing 'not_eligible' line the short, muted " +
    "wording", () => {
    expect(decideBlockedLabel("not_eligible")).toBe(
      "Only reviewers can approve this.",
    );
  });

  it("returns null for null (the caller falls back to the raw reason)", () => {
    expect(decideBlockedLabel(null)).toBeNull();
  });
});

describe("approvalDisplayLabel", () => {
  it("shows the neutral 'Blocked' status when content is not " +
    "approvable", () => {
    const label = approvalDisplayLabel(
      { state: "pending", approvable: false },
      "published",
    );
    expect(label.text).toBe("Blocked");
    expect(label.color).toBeUndefined();
    expect(label.icon.length).toBeGreaterThan(0);
  });

  it("overrides 'Blocked' regardless of the underlying state", () => {
    const states: ApprovalStateCode[] = ["pending", "accepted", "rejected"];
    for (const state of states) {
      expect(
        approvalDisplayLabel({ state, approvable: false }, "published").text,
      ).toBe("Blocked");
    }
  });

  it("falls back to the ordinary decision label when approvable", () => {
    const label = approvalDisplayLabel(
      { state: "pending", approvable: true },
      "published",
    );
    expect(label.text).toBe("Pending approval");
  });

  it("falls back to the ordinary erratum label when approvable", () => {
    const label = approvalDisplayLabel(
      { state: "accepted", approvable: true },
      "published",
      "erratum",
    );
    expect(label.text).toBe("Verified");
  });

  it("shows 'Blocked' for an unapprovable erratum too", () => {
    const label = approvalDisplayLabel(
      { state: "pending", approvable: false },
      "published",
      "erratum",
    );
    expect(label.text).toBe("Blocked");
  });
});

describe("drafts", () => {
  it.each(ALL_APPROVAL_STATES)(
    "every approval state has its own label and explanation: %s",
    (state) => {
      expect(approvalStateLabel(state, "published").text).not.toBe(state);
      expect(approvalStateExplanation(state)).not.toBe("");
      expect(
        approvalStateExplanation(state, "erratum"),
      ).not.toBe("");
    },
  );

  it("labels a draft as a neutral 'Draft'", () => {
    const label = approvalStateLabel("draft", "candidate");

    expect(label.text).toBe("Draft");
    expect(label.color).toBeUndefined();
  });

  it("shows 'Draft', not 'Blocked', for a draft that is not approvable", () => {
    const label = approvalDisplayLabel(
      { state: "draft", approvable: false },
      "published",
    );

    expect(label.text).toBe("Draft");
  });

  it("explains that the draft flag must go first, whatever else holds", () => {
    const decision = approvalStateExplanation("draft", "decision", false);
    const erratum = approvalStateExplanation("draft", "erratum");

    expect(decision).toContain("accepted or rejected");
    expect(decision).toContain('"draft: true"');
    expect(erratum).toContain("verified or rejected");
  });

  it("gives the 'draft' blocker a message", () => {
    expect(decideBlockedLabel("draft")).toContain("draft");
  });
});
