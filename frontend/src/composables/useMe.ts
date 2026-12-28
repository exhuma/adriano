/**
 * Singleton composable for `GET /api/v1/me`: the caller's identity
 * and, per space, their permissions and reviewer eligibility.
 * A signed-out visitor gets the same answer without an identity
 * (`signed_in` false), listing only the public spaces.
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
type MeErrorKind = "forbidden" | "unavailable" | "unknown";

/** A failure to load the caller's identity. */
interface MeError {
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
   * and whenever a check against the policy is
   * needed; a 401 is left to the global re-auth guard (see
   * `src/auth/reauthGuard.ts`), so it clears `me` without setting
   * `error`. Works without a session: the answer then lists the
   * public spaces.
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
              "The identity provider cannot be reached right now.",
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
   * Whether the caller holds *permission* in *space*.
   *
   * :param permission: The permission.
   * :param space: Short name of the space.
   * :returns: `true` if granted there.
   */
  function can(permission: Permission, space: string): boolean {
    return (
      me.value?.spaces.some(
        (entry) =>
          entry.slug === space && entry.permissions.includes(permission),
      ) ?? false
    );
  }

  /** Whether the caller holds *permission* in at least one space. */
  function canAnywhere(permission: Permission): boolean {
    return (
      me.value?.spaces.some((entry) => entry.permissions.includes(permission)) ??
      false
    );
  }

  /** The spaces the caller can see, in the order `/me` lists them. One
   *  they can't read (`publicOnly`) shows its published records only:
   *  no candidates, Not indexed entries or reviewers. */
  function visibleSpaces(): {
    slug: string;
    name: string;
    publicOnly: boolean;
  }[] {
    return (me.value?.spaces ?? []).map(({ slug, name, permissions }) => ({
      slug,
      name,
      publicOnly: !permissions.includes("read"),
    }));
  }

  /** The spaces the caller can read in full. */
  function readableSpaces(): { slug: string; name: string }[] {
    return visibleSpaces().filter((entry) => !entry.publicOnly);
  }

  /** Name of a space `/me` lists, else its short name. */
  function spaceName(space: string): string {
    return me.value?.spaces.find((entry) => entry.slug === space)?.name ?? space;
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
    readableSpaces,
    visibleSpaces,
    spaceName,
  };
}
