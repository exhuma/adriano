/** Shared fixtures for tests that need the caller's `/me` answer. */
import type { MeOut, Permission } from "@/types/auth";

type SpaceEntry = MeOut["spaces"][number];

/** One space entry; "platform" is titled "Platform engineering",
 *  any other id "Payments". */
function spaceEntry(
  id: string,
  access: Pick<SpaceEntry, "public" | "permissions"> & {
    reason?: string;
  },
): SpaceEntry {
  return {
    id,
    title: id === "platform" ? "Platform engineering" : "Payments",
    public: access.public,
    permissions: access.permissions,
    reviewer: { eligible: false, reason: access.reason ?? "n/a" },
  };
}

/**
 * A signed-in caller holding *permissions* on the spaces *ids*.
 *
 * :param permissions: Permissions granted on each of the spaces.
 * :param ids: Space ids; "platform" is titled "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meGranted(permissions: Permission[], ...ids: string[]): MeOut {
  return {
    signed_in: true,
    id: "alice",
    display: "Alice",
    email: null,
    roles: [],
    spaces: ids.map((id) =>
      spaceEntry(id, { public: false, permissions }),
    ),
  };
}

/**
 * A caller who may read the spaces *ids*.
 *
 * :param ids: Space ids; "platform" is titled "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meWith(...ids: string[]): MeOut {
  return meGranted(["read"], ...ids);
}

/**
 * A caller who reads *readable* in full and sees *publicOnly* at the
 * published level only (public spaces without a grant).
 *
 * :param readable: Ids of the spaces the caller may read.
 * :param publicOnly: Ids of public spaces they hold no grant on.
 * :returns: The `/me` answer of that caller.
 */
export function meWithPublic(readable: string[], publicOnly: string[]): MeOut {
  const me = meWith(...readable);
  return {
    ...me,
    spaces: [
      ...me.spaces,
      ...publicOnly.map((id) =>
        spaceEntry(id, { public: true, permissions: [] }),
      ),
    ],
  };
}

/**
 * What `/api/v1/me` answers a visitor without a session: no
 * identity, and the public spaces *publicIds* without any
 * permission.
 *
 * :param publicIds: Ids of the public spaces.
 * :returns: The `/me` answer of that visitor.
 */
export function anonymousMe(...publicIds: string[]): MeOut {
  return {
    signed_in: false,
    id: null,
    display: null,
    email: null,
    roles: [],
    spaces: publicIds.map((id) =>
      spaceEntry(id, {
        public: true,
        permissions: [],
        reason: "not signed in",
      }),
    ),
  };
}
