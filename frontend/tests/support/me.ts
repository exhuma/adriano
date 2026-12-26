/** Shared fixtures for tests that need the caller's `/me` answer. */
import type { MeOut, Permission } from "@/types/auth";

type NamespaceEntry = MeOut["namespaces"][number];

/** One namespace entry; "platform" is titled "Platform engineering",
 *  any other id "Payments". */
function namespaceEntry(
  id: string,
  access: Pick<NamespaceEntry, "public" | "permissions"> & {
    reason?: string;
  },
): NamespaceEntry {
  return {
    id,
    title: id === "platform" ? "Platform engineering" : "Payments",
    public: access.public,
    permissions: access.permissions,
    reviewer: { eligible: false, reason: access.reason ?? "n/a" },
  };
}

/**
 * A signed-in caller holding *permissions* on the namespaces *ids*.
 *
 * :param permissions: Permissions granted on each of the namespaces.
 * :param ids: Namespace ids; "platform" is titled "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meGranted(permissions: Permission[], ...ids: string[]): MeOut {
  return {
    signed_in: true,
    issuer: "adriano-dev",
    subject: "alice",
    display: "Alice",
    email: null,
    roles: [],
    namespaces: ids.map((id) =>
      namespaceEntry(id, { public: false, permissions }),
    ),
  };
}

/**
 * A caller who may read the namespaces *ids*.
 *
 * :param ids: Namespace ids; "platform" is titled "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meWith(...ids: string[]): MeOut {
  return meGranted(["read"], ...ids);
}

/**
 * A caller who reads *readable* in full and sees *publicOnly* at the
 * published level only (public namespaces without a grant).
 *
 * :param readable: Ids of the namespaces the caller may read.
 * :param publicOnly: Ids of public namespaces they hold no grant on.
 * :returns: The `/me` answer of that caller.
 */
export function meWithPublic(readable: string[], publicOnly: string[]): MeOut {
  const me = meWith(...readable);
  return {
    ...me,
    namespaces: [
      ...me.namespaces,
      ...publicOnly.map((id) =>
        namespaceEntry(id, { public: true, permissions: [] }),
      ),
    ],
  };
}

/**
 * What `/api/v1/me` answers a visitor without a session: no
 * identity, and the public namespaces *publicIds* without any
 * permission.
 *
 * :param publicIds: Ids of the public namespaces.
 * :returns: The `/me` answer of that visitor.
 */
export function anonymousMe(...publicIds: string[]): MeOut {
  return {
    signed_in: false,
    issuer: null,
    subject: null,
    display: null,
    email: null,
    roles: [],
    namespaces: publicIds.map((id) =>
      namespaceEntry(id, {
        public: true,
        permissions: [],
        reason: "not signed in",
      }),
    ),
  };
}
