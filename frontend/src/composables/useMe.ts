/**
 * Singleton composable for `GET /api/v1/me`: the caller's identity
 * and, per namespace, their permissions and reviewer eligibility.
 * A signed-out visitor gets the same answer without an identity
 * (`signed_in` false), listing only the public namespaces.
 *
 * Module-level state (no Pinia; `module-vue-vuetify` "State
 * management") so every component sees the same identity without
 * re-fetching, and `useAuth` can call `load`/`clear` from its
 * sign-in/sign-out flows.
 */
import { computed, readonly, ref } from "vue";

import { ApiError } from "@/api";
import { getMe } from "@/api/auth";
import type { MeOut, Permission } from "@/types/auth";
import { errorDetail } from "@/utils/apiErrors";

/** Why `/api/v1/me` could not be loaded, for a tailored message. */
export type MeErrorKind = "forbidden" | "unavailable" | "unknown";

/** A failure to load the caller's identity. */
export interface MeError {
  /** Category driving which message/recovery UI to show. */
  kind: MeErrorKind;
  /** Server-provided detail, when available. */
  detail: string;
}

const me = ref<MeOut | null>(null);
const loading = ref(false);
const error = ref<MeError | null>(null);
/** Whether `/me` describes a signed-in caller (not an anonymous one). */
const signedIn = computed(() => me.value?.signed_in === true);

/** Singleton `/api/v1/me` state and loader, plus permission checks. */
export function useMe() {
  /**
   * Fetch and cache the caller's identity. Call after a sign-in
   * (OIDC or dev) and whenever a check against the policy is
   * needed; a 401 is left to the global re-auth guard (see
   * `src/auth/reauthGuard.ts`), so it clears `me` without setting
   * `error`. Works without a session: the answer then lists the
   * public namespaces.
   */
  async function load(): Promise<void> {
    loading.value = true;
    error.value = null;
    try {
      me.value = await getMe();
    } catch (err) {
      me.value = null;
      if (err instanceof ApiError) {
        if (err.status === 403) {
          error.value = {
            kind: "forbidden",
            detail:
              errorDetail(err) ??
              "You don't have permission to browse the catalog.",
          };
        } else if (err.status === 503) {
          error.value = {
            kind: "unavailable",
            detail:
              errorDetail(err) ??
              "The backend cannot authenticate anyone right now.",
          };
        } else if (err.status !== 401) {
          error.value = {
            kind: "unknown",
            detail: errorDetail(err) ?? "Could not load your account.",
          };
        }
        // 401: the unauthorized handler already took over (redirect
        // or blocking error); leave `error` unset so this composable
        // does not show a second, redundant message.
      } else {
        error.value = { kind: "unknown", detail: "Could not load your account." };
      }
    } finally {
      loading.value = false;
    }
  }

  /** Drop the cached identity (on sign-out). */
  function clear(): void {
    me.value = null;
    error.value = null;
  }

  /**
   * Whether the signed-in caller holds *permission* on *namespace*.
   *
   * :param permission: Permission to check (`"read"` or
   *     `"operate"`).
   * :param namespace: The namespace id the object belongs to.
   * :returns: `true` if granted there.
   */
  function can(permission: Permission, namespace: string): boolean {
    return (
      me.value?.namespaces.some(
        (ns) => ns.id === namespace && ns.permissions.includes(permission),
      ) ?? false
    );
  }

  /**
   * Whether the caller holds *permission* on at least one namespace
   * (for page-level controls, such as "Poll all").
   */
  function canAnywhere(permission: Permission): boolean {
    return (
      me.value?.namespaces.some((ns) => ns.permissions.includes(permission)) ??
      false
    );
  }

  /** The namespaces the caller can read in full, in the order `/me`
   *  lists them: the ones whose candidates, Not indexed entries and
   *  reviewers they can see. */
  function readableNamespaces(): { id: string; title: string }[] {
    return (me.value?.namespaces ?? [])
      .filter((ns) => ns.permissions.includes("read"))
      .map(({ id, title }) => ({ id, title }));
  }

  /**
   * The namespaces the caller can see at all: the ones they can read
   * and the public ones, in the order `/me` lists them. A public
   * namespace the caller cannot read (`publicOnly`) shows its
   * published records only.
   */
  function visibleNamespaces(): {
    id: string;
    title: string;
    publicOnly: boolean;
  }[] {
    return (me.value?.namespaces ?? [])
      .filter((ns) => ns.public || ns.permissions.includes("read"))
      .map(({ id, title, public: isPublic, permissions }) => ({
        id,
        title,
        publicOnly: isPublic && !permissions.includes("read"),
      }));
  }

  /** Title of a namespace `/me` lists (a grant or public), else its id. */
  function namespaceTitle(namespace: string): string {
    return me.value?.namespaces.find((ns) => ns.id === namespace)?.title ?? namespace;
  }

  return {
    me: readonly(me),
    signedIn,
    loading: readonly(loading),
    error: readonly(error),
    load,
    clear,
    can,
    canAnywhere,
    readableNamespaces,
    visibleNamespaces,
    namespaceTitle,
  };
}
