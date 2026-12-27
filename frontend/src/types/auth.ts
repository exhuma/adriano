/**
 * Business-object types for identity and permissions, derived from the generated OpenAPI schema (see
 * `scripts/gen-types.mjs`).
 */
import type { components } from "@/types/openapi";

/** A permission granted on a namespace by an `access` block of `catalog.yaml`. */
export type Permission = components["schemas"]["Permission"];
/** `GET /api/v1/me`: the caller and what they may do. */
export type MeOut = components["schemas"]["MeOut"];
