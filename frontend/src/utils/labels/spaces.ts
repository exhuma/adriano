/**
 * Who may see a space, and what somebody may do there, in words. See
 * `index.ts`.
 */
import type { Permission } from "@/types/auth";
import type { SpaceVisibility } from "@/types/spaces";

import type { StatusLabel } from "./shared";

/** Each visibility: its label, and what it shows to whom. */
export const VISIBILITIES: Record<
  SpaceVisibility,
  StatusLabel & { explanation: string }
> = {
  members: {
    icon: "mdi-lock-outline",
    text: "Members only",
    explanation:
      "Only the people and roles listed under People see this space. " +
      "Nobody else learns that it exists.",
  },
  signed_in: {
    icon: "mdi-account-group-outline",
    text: "Everybody signed in",
    explanation:
      "Everybody who can sign in reads everything in this space, also " +
      "ADRs that are still being reviewed. Only its reviewers and " +
      "managers can change something.",
  },
  public: {
    icon: "mdi-earth",
    text: "Public",
    explanation:
      "Everybody sees the published ADRs, also without signing in. " +
      "Candidates, reviewers' names and comments stay with the people " +
      "of the space.",
  },
};

const PERMISSIONS: [Permission, string][] = [
  ["read", "Read"],
  ["review", "Review"],
  ["manage", "Manage"],
];

/**
 * Name what somebody may do in a space.
 *
 * :param permissions: The stored permissions; reading is part of the
 *     other two, whether it is among them or not.
 * :returns: For example "Read, Review".
 */
export function permissionText(permissions: readonly Permission[]): string {
  return PERMISSIONS.filter(
    ([permission]) => permission === "read" || permissions.includes(permission),
  )
    .map(([, text]) => text)
    .join(", ");
}
