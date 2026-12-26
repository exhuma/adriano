/**
 * Dev sign-in role presets derived from the loaded catalog's roles
 * and namespaces (`GET /auth/dev/roles`).
 *
 * Pure functions only. Like `src/auth/devAuth.ts`, this module is
 * reachable only through the dynamically-imported `DevLoginDialog`,
 * so a production build drops it (`scripts/check-no-dev-auth.sh`).
 *
 * Rules (a preset the catalog cannot satisfy is left out). Grants are
 * per namespace; a *reviewer role* is a role listed in some
 * namespace's `reviewer_roles`:
 * - **Reader:** one role granting `read` but not `operate`, and not
 *   itself a reviewer role.
 * - **Reviewer:** a reviewer role that already grants `read` on the
 *   namespace it reviews; otherwise that reviewer role combined with
 *   a role granting `read` on the same namespace (deciding needs
 *   read there).
 * - **Operator:** a role granting `operate` and `read` on one
 *   namespace; otherwise an `operate` role combined with a role that
 *   reads that namespace. Roles that are not reviewer roles are
 *   preferred, so the Operator preset cannot also decide; a reviewer
 *   role is used only when it is the only one granting `operate`.
 *
 * When several roles qualify, the read-only ones are preferred, then
 * the order the backend lists them in (sorted by name).
 */
import type {
  DevRoleOut,
  DevRolesOut,
  Permission,
} from "@/types/auth";

/** A one-click role preset for the dev sign-in dialog. */
export interface DevRolePreset {
  /** Button label: "Reader", "Reviewer" or "Operator". */
  label: string;
  /** Role names to put into the roles field, in order. */
  roles: string[];
}

function grants(role: DevRoleOut, permission: Permission): boolean {
  return role.permissions.includes(permission);
}

function grantsOn(
  role: DevRoleOut,
  namespace: string,
  permission: Permission,
): boolean {
  return role.namespaces.some(
    (ns) => ns.id === namespace && ns.permissions.includes(permission),
  );
}

function isReadOnly(role: DevRoleOut): boolean {
  return grants(role, "read") && !grants(role, "operate");
}

function names(...roles: DevRoleOut[]): string[] {
  return roles.map((role) => role.name);
}

/**
 * Pick the best role that grants `read` on *namespace*: read-only
 * non-reviewer roles first, then other read-only roles, then any.
 */
function bestReadRole(
  roles: DevRoleOut[],
  reviewerRoles: Set<string>,
  namespace: string,
): DevRoleOut | undefined {
  const readers = roles.filter((r) => grantsOn(r, namespace, "read"));
  return (
    readers.find((r) => isReadOnly(r) && !reviewerRoles.has(r.name)) ??
    readers.find(isReadOnly) ??
    readers[0]
  );
}

function readerPreset(
  roles: DevRoleOut[],
  reviewerRoles: Set<string>,
): string[] | null {
  const role = roles.find((r) => isReadOnly(r) && !reviewerRoles.has(r.name));
  return role ? names(role) : null;
}

function reviewerPreset(
  catalog: DevRolesOut,
  reviewerRoles: Set<string>,
): string[] | null {
  const byName = new Map(catalog.roles.map((role) => [role.name, role]));
  const pairs = catalog.namespaces.flatMap((ns) =>
    ns.reviewer_roles.map((name) => ({
      namespace: ns.id,
      role: byName.get(name) ?? { name, permissions: [], namespaces: [] },
    })),
  );
  const alone =
    pairs.find((p) => isReadOnly(p.role) && grantsOn(p.role, p.namespace, "read")) ??
    pairs.find((p) => grantsOn(p.role, p.namespace, "read"));
  if (alone) {
    return names(alone.role);
  }
  for (const { namespace, role } of pairs) {
    const read = bestReadRole(catalog.roles, reviewerRoles, namespace);
    if (read) {
      return names(read, role);
    }
  }
  return null;
}

/**
 * Build an Operator preset from *candidates* on *namespace*: a role
 * granting both `operate` and `read` there, otherwise an `operate`
 * role plus the best role that reads that namespace.
 */
function operatorFrom(
  candidates: DevRoleOut[],
  catalog: DevRolesOut,
  reviewerRoles: Set<string>,
): string[] | null {
  for (const { id } of catalog.namespaces) {
    const full = candidates.find(
      (r) => grantsOn(r, id, "operate") && grantsOn(r, id, "read"),
    );
    if (full) {
      return names(full);
    }
    const operate = candidates.find((r) => grantsOn(r, id, "operate"));
    const read = bestReadRole(catalog.roles, reviewerRoles, id);
    if (operate && read) {
      return names(read, operate);
    }
  }
  return null;
}

function operatorPreset(
  catalog: DevRolesOut,
  reviewerRoles: Set<string>,
): string[] | null {
  const nonReviewers = catalog.roles.filter((r) => !reviewerRoles.has(r.name));
  return (
    operatorFrom(nonReviewers, catalog, reviewerRoles) ??
    operatorFrom(catalog.roles, catalog, reviewerRoles)
  );
}

/**
 * Derive the dev sign-in presets from the catalog's roles.
 *
 * :param catalog: `GET /auth/dev/roles` response.
 * :returns: Reader, Reviewer and Operator presets, in that order,
 *     leaving out any the catalog cannot satisfy.
 */
export function deriveDevPresets(catalog: DevRolesOut): DevRolePreset[] {
  const reviewerRoles = new Set(
    catalog.namespaces.flatMap((ns) => ns.reviewer_roles),
  );
  const candidates: [string, string[] | null][] = [
    ["Reader", readerPreset(catalog.roles, reviewerRoles)],
    ["Reviewer", reviewerPreset(catalog, reviewerRoles)],
    ["Operator", operatorPreset(catalog, reviewerRoles)],
  ];
  return candidates.flatMap(([label, roles]) =>
    roles ? [{ label, roles }] : [],
  );
}
