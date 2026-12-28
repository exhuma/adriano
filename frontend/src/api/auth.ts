/** Typed calls to the identity endpoint. */
import { api } from "@/api";
import type { MeOut } from "@/types/auth";

export type { MeOut };

/**
 * Describe the caller: identity, permissions, and reviewer
 * eligibility.
 *
 * :returns: The `/api/v1/me` payload.
 * :throws ApiError: `401` if the session has ended, `503` if the
 *     identity provider cannot be reached to renew it.
 */
export function getMe(): Promise<MeOut> {
  return api.get<MeOut>("/api/v1/me");
}
