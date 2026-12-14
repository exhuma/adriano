/**
 * Business-object types for identity, permissions, and dev login,
 * derived from the generated OpenAPI schema (see
 * `scripts/gen-types.mjs`).
 */
import type { components } from "@/types/openapi";

/** A permission granted on a namespace by an `access` block of `catalog.yaml`. */
export type Permission = components["schemas"]["Permission"];
/** Whether the caller may record approval decisions, and why. */
export type ReviewerOut = components["schemas"]["ReviewerOut"];
/** One namespace the caller holds a grant on, with the grants. */
export type MeNamespaceOut = components["schemas"]["MeNamespaceOut"];
/** What a role grants on one namespace (`GET /auth/dev/roles`). */
export type DevRoleNamespaceOut = components["schemas"]["DevRoleNamespaceOut"];
/** The reviewer roles of one namespace's approval policy. */
export type DevNamespaceReviewersOut =
  components["schemas"]["DevNamespaceReviewersOut"];
/** `GET /api/v1/me`: the authenticated caller and what they may do. */
export type MeOut = components["schemas"]["MeOut"];
/** `POST /auth/dev/login` request body. */
export type DevLoginIn = components["schemas"]["DevLoginIn"];
/** One role of the loaded catalog with what it grants (`GET /auth/dev/roles`). */
export type DevRoleOut = components["schemas"]["DevRoleOut"];
/** `GET /auth/dev/roles`: roles and namespaces for dev sign-in presets. */
export type DevRolesOut = components["schemas"]["DevRolesOut"];
/** `POST /api/v1/sources/poll` and `/sources/{id}/poll` response. */
export type PollAcceptedOut = components["schemas"]["PollAcceptedOut"];
