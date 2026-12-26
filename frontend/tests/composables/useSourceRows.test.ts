/**
 * Pin the row derivation of the Sources page: the details-withheld
 * rule for callers who do not operate a namespace, and the recovery
 * hint for those who do.
 */
import { shallowRef } from "vue";
import { describe, expect, it, vi } from "vitest";

import { useSourceRows } from "@/composables/useSourceRows";
import type { SourceOut } from "@/types/sources";

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    can: (permission: string, namespace: string) =>
      permission === "operate" && namespace === "platform",
    namespaceTitle: (namespace: string) => `Title of ${namespace}`,
  }),
}));

const healthy: SourceOut = {
  id: "central",
  namespace: "platform",
  not_indexed_count: 0,
  type: "filesystem",
  intake: ["poll", "push"],
  published_ref: "local",
  enabled: true,
  config_error: null,
  config_error_code: null,
  last_attempt_at: null,
  last_success_at: null,
  last_status: "ok",
  last_error: null,
  stale: false,
};

function rowsFor(...sources: SourceOut[]) {
  return useSourceRows(shallowRef(sources)).rows.value;
}

describe("useSourceRows", () => {
  it("resolves the namespace title, intake and pollability", () => {
    const [row] = rowsFor(healthy);
    expect(row.namespace).toBe("Title of platform");
    expect(row.namespaceId).toBe("platform");
    expect(row.intake).toBe("poll, push");
    expect(row.pollable).toBe(true);
    expect(row.canOperate).toBe(true);
    expect(row.hasProblemDetail).toBe(false);
    expect(row.hint).toBeNull();
  });

  it("gives an operator the detail and a next step for a config error", () => {
    const [row] = rowsFor({
      ...healthy,
      last_status: "failed",
      config_error: "bad ref",
      config_error_code: "invalid_published_ref",
    });
    expect(row.problem.kind).toBe("config");
    expect(row.hint).not.toBeNull();
    expect(row.hasProblemDetail).toBe(true);
  });

  it("flags withheld detail for a caller who does not operate it", () => {
    const [row] = rowsFor({ ...healthy, namespace: "payments", last_status: "failed" });
    expect(row.canOperate).toBe(false);
    expect(row.hasProblemDetail).toBe(true);
  });

  it("shows nothing for a healthy row of a namespace not operated", () => {
    const [row] = rowsFor({ ...healthy, namespace: "payments" });
    expect(row.hasProblemDetail).toBe(false);
  });
});
