/**
 * Singleton auth orchestration for the Backend-for-Frontend session:
 * restores the session on startup, wires the API client's 401/success
 * seams into the re-auth loop guard, and exposes sign-in/out actions
 * for the app shell.
 *
 * The browser holds no tokens. The backend keeps them in a
 * server-side session and hands the browser an HttpOnly cookie, so
 * "am I signed in?" is answered by `GET /auth/session` -- on every
 * page load, which is what lets a reload keep the user signed in.
 *
 * Module-level state (no Pinia; `module-vue-vuetify` "State
 * management"). `initAuth()` is idempotent and called once from
 * `main.ts`.
 */
import { readonly, ref } from "vue";

import {
  api,
  setAuthSuccessHandler,
  setUnauthorizedHandler,
} from "@/api";
import {
  authError,
  handleUnauthorized,
  notifyAuthSuccess,
} from "@/auth/reauthGuard";
import { useMe } from "@/composables/useMe";

/** What this module uses of the `GET /auth/session` response. */
interface SessionStatus {
  signed_in: boolean;
}

/** `POST /auth/logout` response. */
interface LogoutResult {
  sign_out_url: string | null;
}

const meState = useMe();

/** `true` once the startup session check has finished, whatever its
 *  outcome; the shell shows a neutral loading state until then so the
 *  sign-in screen never flashes for a user who is signed in. */
const sessionChecked = ref(false);
/** Whether the app believes a session exists: set when the startup
 *  check finds one, cleared when it ends. A 401 means "session
 *  expired" only while this is set; for a signed-out visitor it is an ordinary answer (see `reauthGuard.ts`). */
const believesSignedIn = ref(false);
let initialized = false;

/** Drop the cached identity. */
function dropIdentity(): void {
  believesSignedIn.value = false;
  meState.clear();
}

/** Drop the local view of the session entirely: identity and any
 *  blocking sign-in error with its re-auth counter. */
function clearLocalSession(): void {
  dropIdentity();
  notifyAuthSuccess();
}

/**
 * Ask the backend whether the browser has a session and load `/me`:
 * the caller's identity with a session, the public namespaces
 * without one (a signed-out visitor may browse those). Never throws:
 * a failed check leaves the user signed out, which shows the sign-in
 * screen.
 *
 * Does not take part in the re-auth loop guard (`trackAuth: false`):
 * a valid session says nothing about whether the API accepts it.
 */
export async function restoreSession(): Promise<void> {
  try {
    const status = await api.get<SessionStatus>("/auth/session", {
      trackAuth: false,
    });
    if (status.signed_in) {
      believesSignedIn.value = true;
    } else {
      dropIdentity();
    }
    await meState.load();
  } catch {
    dropIdentity();
  } finally {
    sessionChecked.value = true;
  }
}

/**
 * Build the backend sign-in URL for the page the user is on.
 *
 * :returns: ``/auth/login?return_to=<current path and query>``.
 */
function loginUrl(): string {
  const here = window.location.pathname + window.location.search;
  return `/auth/login?return_to=${encodeURIComponent(here)}`;
}

/** Wire the API client's auth seams and start the startup session
 *  check. Safe to call more than once; only the first call has any
 *  effect. */
export function initAuth(): void {
  if (initialized) {
    return;
  }
  initialized = true;
  setUnauthorizedHandler(() =>
    handleUnauthorized({
      redirectToSignIn: signIn,
      signedIn: () => believesSignedIn.value,
    }),
  );
  setAuthSuccessHandler(notifyAuthSuccess);
  void restoreSession();
}

/** Begin the sign-in: a full-page navigation to the backend, which
 *  redirects to the IdP and returns to the current page. */
export function signIn(): void {
  window.location.assign(loginUrl());
}

/**
 * Sign out: end the server-side session, drop the cached identity,
 * and follow the IdP's sign-out URL if the backend returned one.
 * Otherwise the signed-out catalog (or the sign-in screen when no
 * namespace is public) appears.
 *
 * The local state is cleared even if the request fails (the server
 * ends the session by expiry regardless), so the UI never claims a
 * signed-in state the user just asked to leave.
 */
export async function signOut(): Promise<void> {
  let signOutUrl: string | null = null;
  try {
    const result = await api.post<LogoutResult>("/auth/logout", undefined, {
      trackAuth: false,
    });
    signOutUrl = result?.sign_out_url ?? null;
  } catch {
    // Fall through: still leave the signed-in UI.
  }
  clearLocalSession();
  if (signOutUrl) {
    window.location.assign(signOutUrl);
    return;
  }
  await meState.load();
}

/** Singleton auth state and actions for the app shell and views. */
export function useAuth() {
  return {
    me: meState.me,
    signedIn: meState.signedIn,
    meLoading: meState.loading,
    meError: meState.error,
    can: meState.can,
    canAnywhere: meState.canAnywhere,
    namespaceTitle: meState.namespaceTitle,
    authError: readonly(authError),
    sessionChecked: readonly(sessionChecked),
    initAuth,
    signIn,
    signOut,
    restoreSession,
  };
}
