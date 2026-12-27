/**
 * Business-object types for spaces, the people in them and
 * invitations, derived from the generated OpenAPI schema (see
 * `scripts/gen-types.mjs`).
 */
import type { components } from "@/types/openapi";

/** Who reads a space besides its people. */
export type SpaceVisibility = components["schemas"]["SpaceVisibility"];
/** A space the caller sees, and what they may do in it. */
export type SpaceOut = components["schemas"]["SpaceOut"];
/** A new space. */
export type SpaceIn = components["schemas"]["SpaceIn"];
/** Everything a manager can change about a space. */
export type SpaceChangeIn = components["schemas"]["SpaceChangeIn"];
/** A person in a space. */
export type MemberOut = components["schemas"]["MemberOut"];
/** A linked role. */
export type RoleOut = components["schemas"]["RoleOut"];
/** An open invitation. */
export type InvitationOut = components["schemas"]["InvitationOut"];
/** A new invitation with its secret. */
export type NewInvitationOut = components["schemas"]["NewInvitationOut"];
/** What an invitation offers. */
export type InvitedToOut = components["schemas"]["InvitedToOut"];
