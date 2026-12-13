/**
 * Ensure dev sign-in presets are derived from the catalog's roles and
 * namespaces: Reader is read-only, Reviewer is a role listed in some
 * namespace's `reviewer_roles` that can also read that namespace
 * (alone, or combined with a role that reads it), Operator needs
 * `operate` (preferring a role that is not a reviewer role) and
 * `read` on the same namespace, and unsatisfiable presets are left
 * out.
 */
import { describe, expect, it } from "vitest";

import { deriveDevPresets } from "@/auth/devPresets";
import type { DevRoleOut, DevRolesOut, Permission } from "@/types/auth";

/** A role granting *permissions* on each namespace in *grants*. */
function role(
  name: string,
  grants: Record<string, Permission[]>,
): DevRoleOut {
  const namespaces = Object.entries(grants).map(([id, permissions]) => ({
    id,
    permissions,
  }));
  return {
    name,
    permissions: [...new Set(namespaces.flatMap((ns) => ns.permissions))].sort(),
    namespaces,
  };
}

/** A catalog whose namespaces are listed with their reviewer roles. */
function catalog(
  roles: DevRoleOut[],
  reviewers: Record<string, string[]>,
): DevRolesOut {
  return {
    roles,
    namespaces: Object.entries(reviewers).map(([id, reviewer_roles]) => ({
      id,
      reviewer_roles,
    })),
  };
}

const ADMIN = role("admin", { platform: ["operate", "read"] });

/** The repository's local `catalog.yaml`. */
const LOCAL = catalog(
  [ADMIN, role("adr-reader", { platform: ["read"] })],
  { platform: ["adr-reviewer"] },
);

/** `catalog.demo.yaml`. */
const DEMO = catalog(
  [
    ADMIN,
    role("adr-reviewer", { platform: ["read"] }),
    role("reader", { platform: ["read"] }),
  ],
  { platform: ["adr-reviewer"] },
);

describe("deriveDevPresets", () => {
  it("combines a read role with a reviewer role that grants nothing", () => {
    expect(deriveDevPresets(LOCAL)).toEqual([
      { label: "Reader", roles: ["adr-reader"] },
      { label: "Reviewer", roles: ["adr-reader", "adr-reviewer"] },
      { label: "Operator", roles: ["admin"] },
    ]);
  });

  it("uses a reviewer role alone when it already grants read", () => {
    expect(deriveDevPresets(DEMO)).toEqual([
      { label: "Reader", roles: ["reader"] },
      { label: "Reviewer", roles: ["adr-reviewer"] },
      { label: "Operator", roles: ["admin"] },
    ]);
  });

  it("never offers a reviewer role as the Reader preset", () => {
    const presets = deriveDevPresets(
      catalog([ADMIN, role("adr-reviewer", { platform: ["read"] })], {
        platform: ["adr-reviewer"],
      }),
    );

    expect(presets.map((preset) => preset.label)).toEqual([
      "Reviewer",
      "Operator",
    ]);
  });

  it("hides Reviewer when there are no reviewer roles", () => {
    const presets = deriveDevPresets({
      ...LOCAL,
      namespaces: [{ id: "platform", reviewer_roles: [] }],
    });

    expect(presets.map((preset) => preset.label)).toEqual([
      "Reader",
      "Operator",
    ]);
  });

  it("hides Operator when no role grants operate", () => {
    const presets = deriveDevPresets(
      catalog([role("adr-reader", { platform: ["read"] })], {
        platform: ["adr-reviewer"],
      }),
    );

    expect(presets).toEqual([
      { label: "Reader", roles: ["adr-reader"] },
      { label: "Reviewer", roles: ["adr-reader", "adr-reviewer"] },
    ]);
  });

  it("combines an operate-only role with a read role", () => {
    const presets = deriveDevPresets(
      catalog(
        [
          role("adr-reader", { platform: ["read"] }),
          role("poller", { platform: ["operate"] }),
        ],
        { platform: [] },
      ),
    );

    expect(presets).toContainEqual({
      label: "Operator",
      roles: ["adr-reader", "poller"],
    });
  });

  it("uses an operator role for Reviewer when it is the only reader", () => {
    const presets = deriveDevPresets(
      catalog([ADMIN], { platform: ["adr-reviewer"] }),
    );

    expect(presets).toEqual([
      { label: "Reviewer", roles: ["admin", "adr-reviewer"] },
      { label: "Operator", roles: ["admin"] },
    ]);
  });

  it("prefers an operate role that is not a reviewer role, so " +
    "Operator cannot also decide", () => {
    const presets = deriveDevPresets(
      catalog(
        [
          role("adr-reader", { platform: ["read"] }),
          role("lead", { platform: ["operate", "read"] }),
          role("ops", { platform: ["operate", "read"] }),
        ],
        { platform: ["lead"] },
      ),
    );

    expect(presets).toContainEqual({ label: "Operator", roles: ["ops"] });
  });

  it("prefers a non-reviewer operate-only role over a reviewer role " +
    "granting operate and read", () => {
    const presets = deriveDevPresets(
      catalog(
        [
          role("adr-reader", { platform: ["read"] }),
          role("lead", { platform: ["operate", "read"] }),
          role("poller", { platform: ["operate"] }),
        ],
        { platform: ["lead"] },
      ),
    );

    expect(presets).toContainEqual({
      label: "Operator",
      roles: ["adr-reader", "poller"],
    });
  });

  it("falls back to a reviewer role when it alone grants operate", () => {
    const presets = deriveDevPresets(
      catalog(
        [
          role("adr-reader", { platform: ["read"] }),
          role("lead", { platform: ["operate", "read"] }),
        ],
        { platform: ["lead"] },
      ),
    );

    expect(presets).toContainEqual({ label: "Operator", roles: ["lead"] });
  });

  it("offers nothing for a catalog without roles", () => {
    expect(deriveDevPresets(catalog([], {}))).toEqual([]);
    expect(
      deriveDevPresets(catalog([], { platform: ["adr-reviewer"] })),
    ).toEqual([]);
  });

  describe("with several namespaces", () => {
    it("reads the reviewed namespace, not any other one", () => {
      const presets = deriveDevPresets(
        catalog(
          [
            role("payments-reader", { payments: ["read"] }),
            role("platform-reader", { platform: ["read"] }),
          ],
          { platform: ["adr-reviewer"] },
        ),
      );

      expect(presets).toContainEqual({
        label: "Reviewer",
        roles: ["platform-reader", "adr-reviewer"],
      });
    });

    it("does not offer Reviewer when the reviewed namespace has no reader", () => {
      const presets = deriveDevPresets(
        catalog([role("payments-reader", { payments: ["read"] })], {
          platform: ["adr-reviewer"],
        }),
      );

      expect(presets.map((preset) => preset.label)).toEqual(["Reader"]);
    });

    it("accepts a reviewer role that reads its own namespace only", () => {
      const presets = deriveDevPresets(
        catalog(
          [
            role("payments-lead", { payments: ["read"] }),
            role("platform-reader", { platform: ["read"] }),
          ],
          { platform: [], payments: ["payments-lead"] },
        ),
      );

      expect(presets).toContainEqual({
        label: "Reviewer",
        roles: ["payments-lead"],
      });
    });

    it("pairs an operate-only role with a reader of the same namespace", () => {
      const presets = deriveDevPresets(
        catalog(
          [
            role("payments-reader", { payments: ["read"] }),
            role("platform-ops", { platform: ["operate"] }),
            role("platform-reader", { platform: ["read"] }),
          ],
          { platform: [], payments: [] },
        ),
      );

      expect(presets).toContainEqual({
        label: "Operator",
        roles: ["platform-reader", "platform-ops"],
      });
    });
  });
});
