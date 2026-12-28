/**
 * Ensure the record page says where a record comes from, and warns
 * when a published record may be older than its file.
 */
import { describe, expect, it } from "vitest";

import type { FreshnessOut, ProvenanceOut } from "@/types/records";
import { freshnessBannerText, provenanceText } from "@/utils/freshness";

function provenance(overrides: Partial<ProvenanceOut> = {}): ProvenanceOut {
  return {
    source_id: "central",
    source: "central",
    project: "platform",
    path: "doc/decisions/2026-01-01-x.md",
    ref: "main",
    source_url: null,
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

function freshness(overrides: Partial<FreshnessOut> = {}): FreshnessOut {
  return {
    last_attempt_at: null,
    last_success_at: "2026-01-01T00:00:00Z",
    last_status: "ok",
    stale: false,
        ...overrides,
  };
}

describe("provenanceText", () => {
  it("describes a candidate by submission ref and time, never a sync", () => {
    const text = provenanceText(
      "candidate",
      provenance({ ref: "feature/x", updated_at: "2026-02-03T10:00:00Z" }),
    );
    expect(text).toContain("Submitted from ref feature/x");
    expect(text.toLowerCase()).not.toContain("sync");
    expect(text.toLowerCase()).not.toContain("published revision");
  });

  it("describes a published record by source/project", () => {
    const text = provenanceText("published", provenance());
    expect(text).toBe("Published from central / platform.");
  });
});

describe("freshnessBannerText", () => {
  it("shows no banner for a candidate", () => {
    expect(
      freshnessBannerText("candidate", provenance(), freshness({ stale: true })),
    ).toBeNull();
  });

  it("shows no banner when the content is fresh", () => {
    expect(
      freshnessBannerText("published", provenance(), freshness({ stale: false })),
    ).toBeNull();
  });

  it.each([
    [{ last_status: "ok" }, "was last synced", "failed"],
    [
      { last_status: "failed", last_attempt_at: "2026-03-01T12:00:00Z" },
      "The last sync of central failed",
      "was last synced",
    ],
    [
      { last_status: "failed", last_success_at: null },
      "was never synced successfully",
      "The last sync",
    ],
  ] as [Partial<FreshnessOut>, string, string][])(
    "warns about an old record and says why: %o",
    (changes, expected, unexpected) => {
      const text = freshnessBannerText(
        "published",
        provenance(),
        freshness({ stale: true, ...changes }),
      );

      expect(text).toContain(expected);
      expect(text).not.toContain(unexpected);
    },
  );
});
