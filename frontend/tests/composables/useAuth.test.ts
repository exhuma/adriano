/**
 * Ensure `useAuth` restores the session from the backend cookie on
 * startup, builds the sign-in URL with a safe `return_to`, resolves
 * 401s through the re-auth loop guard, and signs out by following the
 * IdP's sign-out URL when there is one.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { anonymousMe } from "../support/me";

const apiGet = vi.fn();
const apiPost = vi.fn();
const setUnauthorizedHandler = vi.fn();
const setAuthSuccessHandler = vi.fn();
const getMe = vi.fn();
const assign = vi.fn();

// `useMe` (loaded transitively by `useAuth`) imports `ApiError` from
// "@/api" too, so the mock must still provide it.
class MockApiError extends Error {
  readonly status: number;
  readonly data: unknown;
  constructor(status: number, data: unknown) {
    super(`API request failed with status ${status}`);
    this.status = status;
    this.data = data;
  }
}

vi.mock("@/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
  },
  setUnauthorizedHandler: (...args: unknown[]) =>
    setUnauthorizedHandler(...args),
  setAuthSuccessHandler: (...args: unknown[]) =>
    setAuthSuccessHandler(...args),
  ApiError: MockApiError,
}));

vi.mock("@/api/auth", () => ({
  getMe: (...args: unknown[]) => getMe(...args),
}));

const alice = {
  signed_in: true,
  id: "alice",
  display: "Alice",
  email: null,
  roles: ["admin"],
  namespaces: [
    {
      id: "platform",
      title: "Platform",
      public: false,
      permissions: ["read", "operate"],
      reviewer: { eligible: false, reason: "n/a" },
    },
  ],
};

const anonymous = anonymousMe("docs");

/** Resolve `GET /auth/session` as signed in or not. */
function sessionIs(signedIn: boolean): void {
  apiGet.mockImplementation(async (path: string) => {
    if (path === "/auth/session") {
      return { signed_in: signedIn };
    }
    throw new Error(`unexpected GET ${path}`);
  });
}

async function loadAuth() {
  return import("@/composables/useAuth");
}

describe("useAuth", () => {
  const originalLocation = window.location;

  beforeEach(() => {
    vi.resetModules();
    apiGet.mockReset();
    apiPost.mockReset();
    setUnauthorizedHandler.mockReset();
    setAuthSuccessHandler.mockReset();
    getMe.mockReset().mockResolvedValue(alice);
    assign.mockReset();
    sessionStorage.clear();
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { pathname: "/records/42", search: "?tab=diff", assign },
    });
  });

  afterEach(() => {
    Object.defineProperty(window, "location", {
      configurable: true,
      value: originalLocation,
    });
    vi.restoreAllMocks();
  });

  describe("startup session restore", () => {
    it("loads the identity when the backend reports a session", async () => {
      sessionIs(true);
      const { initAuth, useAuth } = await loadAuth();
      const auth = useAuth();

      expect(auth.sessionChecked.value).toBe(false);
      initAuth();
      await vi.waitFor(() => expect(auth.sessionChecked.value).toBe(true));

      expect(apiGet).toHaveBeenCalledWith("/auth/session", {
        trackAuth: false,
      });
      expect(getMe).toHaveBeenCalledOnce();
      expect(auth.me.value?.display).toBe("Alice");
    });

    it("loads /me anonymously when there is no session", async () => {
      sessionIs(false);
      getMe.mockResolvedValue(anonymous);
      const { initAuth, useAuth } = await loadAuth();
      const auth = useAuth();

      initAuth();
      await vi.waitFor(() => expect(auth.sessionChecked.value).toBe(true));

      expect(getMe).toHaveBeenCalledOnce();
      expect(auth.signedIn.value).toBe(false);
      expect(auth.me.value?.namespaces.map((ns) => ns.id)).toEqual(["docs"]);
    });

    it("is signed in when the session check finds a session", async () => {
      sessionIs(true);
      const { initAuth, useAuth } = await loadAuth();
      const auth = useAuth();

      initAuth();
      await vi.waitFor(() => expect(auth.sessionChecked.value).toBe(true));

      expect(auth.signedIn.value).toBe(true);
    });

    it("treats a failed session check as signed out and finishes checking", async () => {
      apiGet.mockRejectedValue(new Error("network down"));
      const { initAuth, useAuth } = await loadAuth();
      const auth = useAuth();

      initAuth();
      await vi.waitFor(() => expect(auth.sessionChecked.value).toBe(true));

      expect(auth.me.value).toBeNull();
    });

    it("keeps reporting 'checking' while the request is pending", async () => {
      apiGet.mockReturnValue(new Promise(() => {}));
      const { initAuth, useAuth } = await loadAuth();
      const auth = useAuth();

      initAuth();
      await Promise.resolve();

      expect(auth.sessionChecked.value).toBe(false);
    });

    it("initAuth is idempotent: a second call neither re-registers nor re-checks", async () => {
      sessionIs(false);
      const { initAuth } = await loadAuth();
      initAuth();
      initAuth();

      expect(setUnauthorizedHandler).toHaveBeenCalledOnce();
      expect(setAuthSuccessHandler).toHaveBeenCalledOnce();
      expect(apiGet).toHaveBeenCalledOnce();
    });
  });

  describe("sign-in", () => {
    it("navigates to /auth/login with the current path as return_to", async () => {
      const { signIn } = await loadAuth();

      signIn();

      expect(assign).toHaveBeenCalledWith(
        `/auth/login?return_to=${encodeURIComponent("/records/42?tab=diff")}`,
      );
    });
  });

  describe("401 handling", () => {
    /** A 401 arrives while the app believes a session exists. */
    async function unauthorized(): Promise<void> {
      sessionIs(true);
      const { initAuth, useAuth } = await loadAuth();
      initAuth();
      await vi.waitFor(() => expect(useAuth().sessionChecked.value).toBe(true));
      const handler = setUnauthorizedHandler.mock.calls[0]?.[0] as () => void;
      handler();
      await new Promise((resolve) => setTimeout(resolve, 0));
    }

    it("ignores a 401 for a signed-out visitor: no redirect, no blocking error", async () => {
      sessionIs(false);
      getMe.mockResolvedValue(anonymous);
      const guard = await import("@/auth/reauthGuard");
      guard._resetReauthGuardForTests();
      const { initAuth, useAuth } = await loadAuth();
      initAuth();
      await vi.waitFor(() => expect(useAuth().sessionChecked.value).toBe(true));
      const handler = setUnauthorizedHandler.mock.calls[0]?.[0] as () => void;

      handler();
      handler();
      await new Promise((resolve) => setTimeout(resolve, 0));

      expect(assign).not.toHaveBeenCalled();
      expect(guard.authError.value).toBeNull();
    });

    it("redirects to the sign-in once, with the return path", async () => {
      await unauthorized();

      expect(assign).toHaveBeenCalledOnce();
      expect(assign.mock.calls[0]?.[0]).toContain("/auth/login?return_to=");
    });

    it("surfaces a blocking error when signing in did not help", async () => {
      await unauthorized();
      vi.resetModules(); // The sign-in leaves the page and comes back.
      setUnauthorizedHandler.mockReset();
      await unauthorized();

      expect(assign).toHaveBeenCalledOnce();
      const { useAuth } = await loadAuth();
      expect(useAuth().authError.value).not.toBeNull();
    });
  });

  describe("sign-out", () => {
    it("posts the logout, clears the identity and follows sign_out_url", async () => {
      sessionIs(true);
      apiPost.mockResolvedValue({ sign_out_url: "https://idp/logout?x=1" });
      const { initAuth, signOut, useAuth } = await loadAuth();
      const auth = useAuth();
      initAuth();
      await vi.waitFor(() => expect(auth.me.value).not.toBeNull());
      getMe.mockResolvedValue(anonymous);

      await signOut();

      expect(apiPost).toHaveBeenCalledWith("/auth/logout", undefined, {
        trackAuth: false,
      });
      expect(auth.signedIn.value).toBe(false);
      expect(assign).toHaveBeenCalledWith("https://idp/logout?x=1");
    });

    it("stays on the app (sign-in screen) when sign_out_url is null", async () => {
      sessionIs(true);
      apiPost.mockResolvedValue({ sign_out_url: null });
      const { initAuth, signOut, useAuth } = await loadAuth();
      const auth = useAuth();
      initAuth();
      await vi.waitFor(() => expect(auth.me.value).not.toBeNull());
      getMe.mockResolvedValue(anonymous);

      await signOut();

      expect(auth.signedIn.value).toBe(false);
      expect(assign).not.toHaveBeenCalled();
    });

    it("still leaves the signed-in state when the logout request fails", async () => {
      sessionIs(true);
      apiPost.mockRejectedValue(new Error("network down"));
      const { initAuth, signOut, useAuth } = await loadAuth();
      const auth = useAuth();
      initAuth();
      await vi.waitFor(() => expect(auth.me.value).not.toBeNull());
      getMe.mockResolvedValue(anonymous);

      await signOut();

      expect(auth.signedIn.value).toBe(false);
      expect(assign).not.toHaveBeenCalled();
    });
  });
});
