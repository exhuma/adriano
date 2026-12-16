/**
 * Business-object types for identity, permissions, and dev login,
 * derived from the generated OpenAPI schema (see
 * `scripts/gen-types.mjs`).
 */
import type { components } from "@/types/openapi";

/** A permission granted on a namespace by an `access` block of `catalog.yaml`. */
export type Permission = components["schemas"]["Permission"];
/** `GET /api/v1/me`: the authenticated caller and what they may do. */
export type MeOut = components["schemas"]["MeOut"];
/** `POST /auth/dev/login` request body. */
export type DevLoginIn = components["schemas"]["DevLoginIn"];
/** One role of the loaded catalog with what it grants (`GET /auth/dev/roles`). */
export type DevRoleOut = components["schemas"]["DevRoleOut"];
/** `GET /auth/dev/roles`: roles and namespaces for dev sign-in presets. */
export type DevRolesOut = components["schemas"]["DevRolesOut"];
