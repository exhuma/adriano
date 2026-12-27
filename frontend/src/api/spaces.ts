/**
 * API calls for spaces, the people in them and invitations.
 */
import { api } from "@/api";
import type { Permission } from "@/types/auth";
import type {
  InvitationOut,
  InvitedToOut,
  MemberOut,
  NewInvitationOut,
  RoleOut,
  SpaceChangeIn,
  SpaceIn,
  SpaceOut,
} from "@/types/spaces";

const SPACES = "/api/v1/spaces";

/** Address of *space*, or of something in it, at the API. */
export function spaceUrl(space: string, ...parts: string[]): string {
  return [SPACES, ...[space, ...parts].map(encodeURIComponent)].join("/");
}

/** List the spaces the caller sees, by short name. */
export function listSpaces(): Promise<SpaceOut[]> {
  return api.get(SPACES);
}

/** Describe one space, as the caller sees it. */
export function getSpace(space: string): Promise<SpaceOut> {
  return api.get(spaceUrl(space));
}

/** Create a space; its creator gets every permission. */
export function createSpace(body: SpaceIn): Promise<SpaceOut> {
  return api.post(SPACES, body);
}

/** Change the settings of a space. */
export function changeSpace(
  space: string,
  body: SpaceChangeIn,
): Promise<SpaceOut> {
  return api.put(spaceUrl(space), body);
}

/** Delete a space with its sources and records. */
export function deleteSpace(space: string): Promise<void> {
  return api.delete(spaceUrl(space));
}

/** List the people of a space. */
export function listMembers(space: string): Promise<MemberOut[]> {
  return api.get(spaceUrl(space, "members"));
}

/** Replace the permissions of a member. */
export function changeMember(
  space: string,
  userId: string,
  permissions: Permission[],
): Promise<MemberOut> {
  return api.put(spaceUrl(space, "members", userId), { permissions });
}

/** Remove a member; everybody may remove themselves. */
export function removeMember(space: string, userId: string): Promise<void> {
  return api.delete(spaceUrl(space, "members", userId));
}

/** List the linked roles. */
export function listRoles(space: string): Promise<RoleOut[]> {
  return api.get(spaceUrl(space, "roles"));
}

/** Give everybody with a role these permissions. */
export function linkRole(
  space: string,
  role: string,
  permissions: Permission[],
): Promise<RoleOut> {
  return api.put(spaceUrl(space, "roles"), { role, permissions });
}

/** Take the permissions of a role away. */
export function unlinkRole(space: string, role: string): Promise<void> {
  // In the query: the name of a role may contain slashes.
  return api.delete(
    `${spaceUrl(space, "roles")}?role=${encodeURIComponent(role)}`,
  );
}

/** List the open invitations. */
export function listInvitations(space: string): Promise<InvitationOut[]> {
  return api.get(spaceUrl(space, "invitations"));
}

/** Create an invitation; the answer is the only one with its token. */
export function invite(
  space: string,
  permissions: Permission[],
  note: string,
): Promise<NewInvitationOut> {
  return api.post(spaceUrl(space, "invitations"), { permissions, note });
}

/** Withdraw an invitation; its link stops working. */
export function withdrawInvitation(space: string, id: string): Promise<void> {
  return api.delete(spaceUrl(space, "invitations", id));
}

/** Tell what an invitation offers. The token is sent in the body, so
 *  that no log records it. */
export function lookUpInvitation(token: string): Promise<InvitedToOut> {
  return api.post("/api/v1/invitations/lookup", { token });
}

/** Become a member of the space. */
export function acceptInvitation(token: string): Promise<SpaceOut> {
  return api.post("/api/v1/invitations/accept", { token });
}

/** Give a space a new manager; only for admins of the instance. */
export function appointManager(
  space: string,
  userId: string,
  displayName: string,
): Promise<void> {
  return api.post(spaceUrl(space, "managers"), {
    user_id: userId,
    display_name: displayName,
  });
}
