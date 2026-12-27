/** Shared fixtures for tests that need the caller's `/me` answer. */
import type { MeOut, Permission } from "@/types/auth";

type SpaceEntry = MeOut["spaces"][number];

/** One space entry; "platform" is named "Platform engineering",
 *  any other "Payments". */
function spaceEntry(
  slug: string,
  access: Pick<SpaceEntry, "visibility" | "permissions"> & {
    reason?: string;
  },
): SpaceEntry {
  return {
    slug,
    name: slug === "platform" ? "Platform engineering" : "Payments",
    description: "",
    visibility: access.visibility,
    approval_required: true,
    allow_self_approval: false,
    accepts_shared_runners: null,
    permissions: access.permissions,
    reviewer: { eligible: false, reason: access.reason ?? "n/a" },
  };
}

/**
 * A signed-in caller holding *permissions* on the spaces *slugs*.
 *
 * :param permissions: Permissions granted on each of the spaces.
 * :param slugs: Short names; "platform" is named "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meGranted(permissions: Permission[], ...slugs: string[]): MeOut {
  return {
    signed_in: true,
    id: "alice",
    display: "Alice",
    email: null,
    roles: [],
    is_admin: false,
    may_create_spaces: false,
    spaces: slugs.map((slug) =>
      spaceEntry(slug, { visibility: "members", permissions }),
    ),
  };
}

/**
 * A caller who may read the spaces *slugs*.
 *
 * :param slugs: Short names; "platform" is named "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meWith(...slugs: string[]): MeOut {
  return meGranted(["read"], ...slugs);
}

/**
 * A caller who reads *readable* in full and sees *publicOnly* at the
 * published level only (public spaces without a grant).
 *
 * :param readable: Short names of the spaces the caller may read.
 * :param publicOnly: Short names of public spaces they hold no grant on.
 * :returns: The `/me` answer of that caller.
 */
export function meWithPublic(readable: string[], publicOnly: string[]): MeOut {
  const me = meWith(...readable);
  return {
    ...me,
    spaces: [
      ...me.spaces,
      ...publicOnly.map((slug) =>
        spaceEntry(slug, { visibility: "public", permissions: [] }),
      ),
    ],
  };
}

/**
 * What `/api/v1/me` answers a visitor without a session: no
 * identity, and the public spaces *publicSlugs* without any
 * permission.
 *
 * :param publicSlugs: Short names of the public spaces.
 * :returns: The `/me` answer of that visitor.
 */
export function anonymousMe(...publicSlugs: string[]): MeOut {
  return {
    signed_in: false,
    id: null,
    display: null,
    email: null,
    roles: [],
    is_admin: false,
    may_create_spaces: false,
    spaces: publicSlugs.map((slug) =>
      spaceEntry(slug, {
        visibility: "public",
        permissions: [],
        reason: "not signed in",
      }),
    ),
  };
}
