/**
 * Ensure the record routes address an ADR by namespace and UUID and
 * a candidate by namespace, UUID and ref, that a ref containing
 * slashes round-trips through the candidate route, and that the old
 * namespace-less paths fall through to the catch-all.
 */
import { describe, expect, it } from "vitest";

import router from "@/router";
import { candidatePath, recordPath } from "@/utils/recordPaths";

const UUID = "22222222-2222-2222-2222-222222222222";

describe("record routes", () => {
  it("routes /ns/:ns/records/:uuid to the ADR page", () => {
    const resolved = router.resolve(`/ns/platform/records/${UUID}`);

    expect(resolved.name).toBe("record");
    expect(resolved.params.ns).toBe("platform");
    expect(resolved.params.uuid).toBe(UUID);
  });

  it("routes a candidate path to the candidate page with the ref intact", () => {
    const resolved = router.resolve(
      `/ns/platform/records/${UUID}/candidates/feature/x`,
    );

    expect(resolved.name).toBe("record-candidate");
    expect(resolved.params.ns).toBe("platform");
    expect(resolved.params.uuid).toBe(UUID);
    expect(resolved.params.ref).toBe("feature/x");
  });

  it("hands the namespace to the view as a prop", async () => {
    const resolved = router.resolve(`/ns/platform/records/${UUID}`);
    const props = resolved.matched[0].props.default as (
      route: typeof resolved,
    ) => Record<string, unknown>;

    expect(props(resolved)).toEqual({ namespace: "platform", uuid: UUID });
  });

  it("sends the old namespace-less record paths to the catch-all", () => {
    expect(router.resolve(`/records/${UUID}`).name).toBe("not-found");
    expect(
      router.resolve(`/records/${UUID}/candidates/feature/x`).name,
    ).toBe("not-found");
  });

  it("round-trips a ref with slashes and reserved characters", () => {
    const path = candidatePath("platform", UUID, "feature/a b#1");
    const resolved = router.resolve(path);

    expect(path).toBe(
      `/ns/platform/records/${UUID}/candidates/feature/a%20b%231`,
    );
    expect(resolved.params.ref).toBe("feature/a b#1");
  });

  it("opens a candidate on its own page and a published row on the ADR page", () => {
    expect(
      recordPath("platform", UUID, { kind: "candidate", ref: "feature/x" }),
    ).toBe(`/ns/platform/records/${UUID}/candidates/feature/x`);
    expect(
      recordPath("platform", UUID, { kind: "published", ref: "main" }),
    ).toBe(`/ns/platform/records/${UUID}`);
    expect(recordPath("platform", UUID)).toBe(`/ns/platform/records/${UUID}`);
  });

  it("marks the pages that show internal state as needing a session", () => {
    const needsSession = (path: string) =>
      router.resolve(path).matched.some((r) => r.meta.requiresSession === true);

    expect(needsSession("/sources")).toBe(true);
    expect(needsSession("/not-indexed")).toBe(true);
    expect(needsSession("/not-indexed/entry")).toBe(true);
    expect(needsSession("/")).toBe(false);
    expect(needsSession(`/ns/platform/records/${UUID}`)).toBe(false);
  });
});
