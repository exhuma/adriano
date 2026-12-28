/** Tests for the shared ref encoder and the record paths. */
import { describe, expect, it } from "vitest";

import { candidatePath, encodeRefPath, recordPath } from "@/utils/recordPaths";

describe("encodeRefPath", () => {
  it("Ensure segments are encoded and slashes are kept", () => {
    expect(encodeRefPath("feature/a b#1")).toBe("feature/a%20b%231");
  });
});

describe("candidatePath", () => {
  it("Ensure the ref is encoded as a path remainder", () => {
    expect(candidatePath("team-a", "u/1", "feature/a b")).toBe(
      "/spaces/team-a/records/u%2F1/candidates/feature/a%20b",
    );
  });
});

describe("recordPath", () => {
  it("Ensure the space leads the path and is encoded", () => {
    expect(recordPath("team-a", "u1")).toBe("/spaces/team-a/records/u1");
    expect(recordPath("a/b", "u1")).toBe("/spaces/a%2Fb/records/u1");
  });

  it("Ensure a candidate row opens its own page in the same space", () => {
    expect(recordPath("team-a", "u1", { kind: "candidate", ref: "f/x" })).toBe(
      "/spaces/team-a/records/u1/candidates/f/x",
    );
  });
});
