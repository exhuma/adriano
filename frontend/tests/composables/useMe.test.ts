/**
 * Ensure `useMe` answers permission checks per space: a grant on
 * one space says nothing about another, `canAnywhere` asks about
 * any space, and a space's name falls back to its short name.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

const getMe = vi.fn();

vi.mock("@/api/auth", () => ({
  getMe: (...args: unknown[]) => getMe(...args),
}));

import { useMe } from "@/composables/useMe";
import type { MeOut, Permission } from "@/types/auth";
import { anonymousMe, meWith } from "../support/me";

function space(
  slug: string,
  name: string,
  permissions: Permission[],
): MeOut["spaces"][number] {
  return { ...meWith("x").spaces[0], slug, name, permissions };
}

const ME: MeOut = {
  ...meWith(),
  spaces: [
    space("platform", "Platform engineering", ["manage", "read"]),
    space("payments", "Payments", ["read"]),
  ],
};

describe("useMe permissions", () => {
  beforeEach(() => {
    useMe().clear();
    getMe.mockReset();
  });

  it("grants nothing before the identity is loaded", () => {
    const { can, canAnywhere } = useMe();

    expect(can("read", "platform")).toBe(false);
    expect(canAnywhere("read")).toBe(false);
  });

  it("checks the grant on the space asked about", async () => {
    getMe.mockResolvedValue(ME);
    const { load, can } = useMe();
    await load();

    expect(can("manage", "platform")).toBe(true);
    expect(can("manage", "payments")).toBe(false);
    expect(can("read", "payments")).toBe(true);
  });

  it("denies a space the caller has no grant on", async () => {
    getMe.mockResolvedValue(ME);
    const { load, can } = useMe();
    await load();

    expect(can("read", "secret")).toBe(false);
  });

  it("answers canAnywhere from any space", async () => {
    getMe.mockResolvedValue({
      ...ME,
      spaces: [ME.spaces[1]],
    });
    const { load, canAnywhere } = useMe();
    await load();

    expect(canAnywhere("read")).toBe(true);
    expect(canAnywhere("manage")).toBe(false);
  });

  it("names a space by its name, else by its short name", async () => {
    getMe.mockResolvedValue(ME);
    const { load, spaceName } = useMe();
    await load();

    expect(spaceName("platform")).toBe("Platform engineering");
    expect(spaceName("elsewhere")).toBe("elsewhere");
  });

  it("lists the spaces the caller can see: read or public", async () => {
    getMe.mockResolvedValue({
      ...ME,
      spaces: [
        ...ME.spaces,
        space("docs", "Docs", []),
      ],
    });
    const { load, visibleSpaces, readableSpaces } = useMe();
    await load();

    expect(visibleSpaces()).toEqual([
      { slug: "platform", name: "Platform engineering", publicOnly: false },
      { slug: "payments", name: "Payments", publicOnly: false },
      { slug: "docs", name: "Docs", publicOnly: true },
    ]);
    // Reading in full is a narrower question than seeing.
    expect(readableSpaces().map((entry) => entry.slug)).toEqual([
      "platform",
      "payments",
    ]);
  });

  it("answers an anonymous caller from the public spaces alone", async () => {
    getMe.mockResolvedValue(anonymousMe("docs"));
    const { load, signedIn, visibleSpaces, can, canAnywhere } = useMe();
    await load();

    expect(signedIn.value).toBe(false);
    expect(visibleSpaces()).toHaveLength(1);
    expect(can("read", "docs")).toBe(false);
    expect(canAnywhere("manage")).toBe(false);
  });
});
