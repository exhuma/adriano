/**
 * Ensure the re-authentication loop guard redirects exactly once per
 * failure episode, stops and surfaces a blocking error on a second
 * 401 without an intervening success, and resets cleanly after a
 * success (`module-auth-oidc-vue` "Re-authentication loop guard").
 */
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  _resetReauthGuardForTests,
  authError,
  handleUnauthorized,
  notifyAuthSuccess,
} from "@/auth/reauthGuard";

const ATTEMPT_KEY = "adriano.reauthAttempts";

/** What coming back from the sign-in does: a new page, same storage. */
function comeBack(): void {
  const attempts = sessionStorage.getItem(ATTEMPT_KEY);
  _resetReauthGuardForTests();
  if (attempts !== null) {
    sessionStorage.setItem(ATTEMPT_KEY, attempts);
  }
}

/** The app believes a session exists (so a 401 means "expired"). */
const signedIn = () => true;

describe("reauthGuard", () => {
  beforeEach(() => {
    _resetReauthGuardForTests();
    sessionStorage.clear();
  });

  it("redirects exactly once for the 401s of one page", () => {
    const redirectToSignIn = vi.fn();

    handleUnauthorized({ redirectToSignIn, signedIn });
    handleUnauthorized({ redirectToSignIn, signedIn });

    expect(redirectToSignIn).toHaveBeenCalledOnce();
    expect(authError.value).toBeNull();
  });

  it("blocks instead of redirecting again when signing in did not help", () => {
    const redirectToSignIn = vi.fn();
    handleUnauthorized({ redirectToSignIn, signedIn });
    comeBack();

    handleUnauthorized({ redirectToSignIn, signedIn });

    expect(redirectToSignIn).toHaveBeenCalledOnce();
    expect(authError.value).toContain("Sign out");
  });

  it("starts over after a success", () => {
    const redirectToSignIn = vi.fn();
    handleUnauthorized({ redirectToSignIn, signedIn });
    comeBack();
    handleUnauthorized({ redirectToSignIn, signedIn });

    notifyAuthSuccess();

    expect(authError.value).toBeNull();
    comeBack();
    handleUnauthorized({ redirectToSignIn, signedIn });
    expect(redirectToSignIn).toHaveBeenCalledTimes(2);
  });

  it("ignores a 401 for a visitor the app believes is signed out", () => {
    const redirectToSignIn = vi.fn();

    // However often it repeats, a signed-out 401 never redirects and
    // never surfaces the blocking error: no loop is possible.
    for (let attempt = 0; attempt < 3; attempt += 1) {
      handleUnauthorized({ redirectToSignIn, signedIn: () => false });
    }

    expect(redirectToSignIn).not.toHaveBeenCalled();
    expect(authError.value).toBeNull();
    expect(sessionStorage.getItem(ATTEMPT_KEY)).toBeNull();
  });
});
