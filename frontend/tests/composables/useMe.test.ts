/**
 * Ensure `useMe` answers permission checks per namespace: a grant on
 * one namespace says nothing about another, `canAnywhere` asks about
 * any namespace, and a namespace's title falls back to its id.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

const getMe = vi.fn();

vi.mock("@/api/auth", () => ({
  getMe: (...args: unknown[]) => getMe(...args),
}));

import { useMe } from "@/composables/useMe";
import type { MeOut } from "@/types/auth";

const ME: MeOut = {
  signed_in: true,
  issuer: "adriano-dev",
  subject: "alice",
  display: "Alice",
  email: null,
  roles: ["dev"],
  namespaces: [
    {
      id: "platform",
      title: "Platform engineering",
      public: false,
      permissions: ["read", "operate"],
      reviewer: { eligible: true, reason: "listed" },
    },
    {
      id: "payments",
      title: "Payments",
      public: false,
      permissions: ["read"],
      reviewer: { eligible: false, reason: "not listed" },
    },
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

  it("checks the grant on the namespace asked about", async () => {
    getMe.mockResolvedValue(ME);
    const { load, can } = useMe();
    await load();

    expect(can("operate", "platform")).toBe(true);
    expect(can("operate", "payments")).toBe(false);
    expect(can("read", "payments")).toBe(true);
  });

  it("denies a namespace the caller has no grant on", async () => {
    getMe.mockResolvedValue(ME);
    const { load, can } = useMe();
    await load();

    expect(can("read", "secret")).toBe(false);
  });

  it("answers canAnywhere from any namespace", async () => {
    getMe.mockResolvedValue({
      ...ME,
      namespaces: [ME.namespaces[1]],
    });
    const { load, canAnywhere } = useMe();
    await load();

    expect(canAnywhere("read")).toBe(true);
    expect(canAnywhere("operate")).toBe(false);
  });

  it("names a namespace by its title, else by its id", async () => {
    getMe.mockResolvedValue(ME);
    const { load, namespaceTitle } = useMe();
    await load();

    expect(namespaceTitle("platform")).toBe("Platform engineering");
    expect(namespaceTitle("elsewhere")).toBe("elsewhere");
  });

  it("lists the namespaces the caller can see: read or public", async () => {
    getMe.mockResolvedValue({
      ...ME,
      namespaces: [
        ...ME.namespaces,
        {
          id: "docs",
          title: "Docs",
          public: true,
          permissions: [],
          reviewer: { eligible: false, reason: "not listed" },
        },
        {
          id: "wiki",
          title: "Wiki",
          public: true,
          permissions: ["read"],
          reviewer: { eligible: false, reason: "not listed" },
        },
      ],
    });
    const { load, visibleNamespaces, readableNamespaces } = useMe();
    await load();

    expect(visibleNamespaces()).toEqual([
      { id: "platform", title: "Platform engineering", publicOnly: false },
      { id: "payments", title: "Payments", publicOnly: false },
      { id: "docs", title: "Docs", publicOnly: true },
      { id: "wiki", title: "Wiki", publicOnly: false },
    ]);
    // Reading in full is a narrower question than seeing.
    expect(readableNamespaces().map((ns) => ns.id)).toEqual([
      "platform",
      "payments",
      "wiki",
    ]);
  });

  it("answers an anonymous caller from the public namespaces alone", async () => {
    getMe.mockResolvedValue({
      signed_in: false,
      issuer: null,
      subject: null,
      display: null,
      email: null,
      roles: [],
      namespaces: [
        {
          id: "docs",
          title: "Docs",
          public: true,
          permissions: [],
          reviewer: { eligible: false, reason: "not signed in" },
        },
      ],
    });
    const { load, signedIn, visibleNamespaces, can, canAnywhere } = useMe();
    await load();

    expect(signedIn.value).toBe(false);
    expect(visibleNamespaces()).toHaveLength(1);
    expect(can("read", "docs")).toBe(false);
    expect(canAnywhere("operate")).toBe(false);
  });
});
