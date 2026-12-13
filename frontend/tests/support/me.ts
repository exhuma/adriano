/** Shared fixtures for tests that need the caller's `/me` answer. */
import type { MeOut } from "@/types/auth";

/**
 * A caller who may read the namespaces *ids*.
 *
 * :param ids: Namespace ids; "platform" is titled "Platform
 *     engineering", any other "Payments".
 * :returns: The `/me` answer of that caller.
 */
export function meWith(...ids: string[]): MeOut {
  return {
    signed_in: true,
    issuer: "adriano-dev",
    subject: "alice",
    display: "Alice",
    email: null,
    roles: [],
    namespaces: ids.map((id) => ({
      id,
      title: id === "platform" ? "Platform engineering" : "Payments",
      public: false,
      permissions: ["read" as const],
      reviewer: { eligible: false, reason: "n/a" },
    })),
  };
}
