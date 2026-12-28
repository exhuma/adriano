/**
 * The token of the invitation that somebody has opened.
 *
 * It arrives in the fragment of the address, which browsers don't send
 * to servers. The sign-in leaves the page and would lose it, so it
 * waits in `sessionStorage` (this tab only) until the invitation is
 * accepted, declined or found invalid. It never goes into a query, a
 * path or a log.
 */
import { readonly, ref } from "vue";

const KEY = "adriano.invitation";

const token = ref<string | null>(stored());

function stored(): string | null {
  try {
    return sessionStorage.getItem(KEY);
  } catch {
    return null;
  }
}

/** Remember the token of an invitation link. */
export function keepInvitation(value: string): void {
  token.value = value;
  try {
    sessionStorage.setItem(KEY, value);
  } catch {
    // It still works for somebody who is signed in already.
  }
}

/** Forget the token everywhere. */
export function dropInvitation(): void {
  token.value = null;
  try {
    sessionStorage.removeItem(KEY);
  } catch {
    // Then it was never stored either.
  }
}

/** The open invitation, if there is one. */
export function useInvitation() {
  return { token: readonly(token), drop: dropInvitation };
}
