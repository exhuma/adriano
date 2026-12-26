/**
 * Shared mocks for the Sources view tests. A test file wires them in
 * with `vi.mock` factories that import this module, so the API
 * functions, the caller's permissions and the breakpoint are shared
 * state the test can steer. Kept apart from `mountSourcesView.ts`,
 * which imports the Vuetify plugin and would clash with the mock of
 * "vuetify".
 */
import { ref } from "vue";
import { vi } from "vitest";

export const listSources = vi.fn();
export const requestPoll = vi.fn();
export const getPollJob = vi.fn();
export const listRunners = vi.fn();

/** What the mocked `useAuth` lets the caller do. */
export const viewState = {
  canOperate: true,
  /** Namespaces the caller reads but does not operate. */
  readOnlyNamespaces: [] as string[],
};

/** `useDisplay().smAndDown`, flipped by the narrow-width tests. */
export const smAndDownRef = ref(false);

/** Factory for `vi.mock("@/api/sources", ...)`. */
export function sourcesApiMock() {
  return {
    listSources: (...args: unknown[]) => listSources(...args),
    requestPoll: (...args: unknown[]) => requestPoll(...args),
    getPollJob: (...args: unknown[]) => getPollJob(...args),
    listRunners: (...args: unknown[]) => listRunners(...args),
  };
}

/** Factory for `vi.mock("@/composables/useAuth", ...)`. */
export function authMock() {
  return {
    useAuth: () => ({
      can: (permission: string, namespace: string) =>
        permission === "operate" &&
        viewState.canOperate &&
        !viewState.readOnlyNamespaces.includes(namespace),
      canAnywhere: (permission: string) =>
        permission === "operate" && viewState.canOperate,
      namespaceTitle: (namespace: string) =>
        ({ platform: "Platform engineering", payments: "Payments" })[
          namespace
        ] ?? namespace,
    }),
  };
}

/**
 * Factory for `vi.mock("vuetify", ...)`. The view reads the breakpoint
 * via `useDisplay()`, which under jsdom resolves against a real
 * `window` size a test cannot easily resize (same approach as
 * `tests/App.test.ts`). Only `useDisplay` is replaced.
 */
export function vuetifyMock(actual: Record<string, unknown>) {
  return { ...actual, useDisplay: () => ({ smAndDown: smAndDownRef }) };
}

/** Put every mock and the caller's permissions back to the defaults. */
export function resetSourcesMocks(): void {
  viewState.canOperate = true;
  viewState.readOnlyNamespaces = [];
  smAndDownRef.value = false;
  listSources.mockReset();
  requestPoll.mockReset();
  getPollJob.mockReset();
  listRunners.mockReset();
  listRunners.mockResolvedValue([]);
}
