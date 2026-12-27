/**
 * Business-object types for identity and permissions, derived from the generated OpenAPI schema (see
 * `scripts/gen-types.mjs`).
 */
import type { components } from "@/types/openapi";

/** What somebody may do in a space. */
export type Permission = components["schemas"]["Permission"];
/** `GET /api/v1/me`: the caller and what they may do. */
export type MeOut = components["schemas"]["MeOut"];
