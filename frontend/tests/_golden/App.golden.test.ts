/** Golden pin of the App shell: sign-in screen, user menu, dev chip. */
import { flushPromises, mount } from "@vue/test-utils";
import { computed, ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import vuetify from "@/plugins/vuetify";
import type { HealthPayload } from "@/types/health";
import type { MeOut } from "@/types/auth";
import { meGranted } from "../support/me";

const mdAndUpRef = ref(true);
vi.mock("vuetify", async (importOriginal) => {
  const actual = await importOriginal<typeof import("vuetify")>();
  return { ...actual, useDisplay: () => ({ mdAndUp: mdAndUpRef }) };
});

const healthPayload = ref<HealthPayload | null>(null);
const meRef = ref<MeOut | null>(null);
const authModeRef = ref<"oidc" | "dev" | null>(null);
const sessionCheckedRef = ref(true);
const signOut = vi.fn();
const signInWithOidc = vi.fn();

vi.mock("@/composables/useHealth", () => ({
  useHealth: () => ({ state: ref("ok"), payload: healthPayload, check: vi.fn() }),
}));
vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    me: meRef,
    signedIn: computed(() => meRef.value?.signed_in === true),
    canAnywhere: (p: string) =>
      meRef.value?.namespaces.some((ns) => (ns.permissions as string[]).includes(p)) ?? false,
    meError: ref(null),
    authMode: authModeRef,
    authError: ref(null),
    sessionChecked: sessionCheckedRef,
    oidcEnabled: true,
    devAuthEnabled: false,
    devDialogOpen: ref(false),
    initAuth: vi.fn(),
    signInWithOidc,
    openDevLogin: vi.fn(),
    signOut,
  }),
}));

async function mountApp(attach = false) {
  const App = (await import("@/App.vue")).default;
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", component: { template: "<div>catalog page</div>" } }],
  });
  await router.push("/");
  await router.isReady();
  const wrapper = mount(App, {
    global: { plugins: [router, vuetify] },
    ...(attach ? { attachTo: document.body } : {}),
  });
  await flushPromises();
  return wrapper;
}

describe("golden: App shell", () => {
  beforeEach(() => {
    healthPayload.value = { status: "ok", database: "ok", auth: "dev" };
    meRef.value = null;
    authModeRef.value = null;
    sessionCheckedRef.value = true;
    mdAndUpRef.value = true;
    signOut.mockReset();
    signInWithOidc.mockReset();
  });
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("signed out: the sign-in screen, no catalog page", async () => {
    const wrapper = await mountApp();
    expect(wrapper.text()).toContain("Sign in to browse the decision catalog");
    expect(wrapper.text()).not.toContain("catalog page");
    expect(wrapper.text()).not.toContain("DEV LOGIN");
  });

  it("checking the session: neutral loading, no sign-in screen", async () => {
    sessionCheckedRef.value = false;
    const wrapper = await mountApp();
    // Shown only after a second.
    await vi.waitFor(
      () => expect(wrapper.text()).toContain("Checking your session"),
      { timeout: 3000 },
    );
    expect(wrapper.text()).not.toContain("Sign in to browse the decision catalog");
  });

  it("auth unconfigured: blocking screen", async () => {
    healthPayload.value = { status: "ok", database: "ok", auth: "unconfigured" };
    const wrapper = await mountApp();
    expect(wrapper.text()).toContain("Authentication is not configured");
  });

  it("signed in: nav links, page, and user menu with Sign out", async () => {
    meRef.value = meGranted(["read", "operate"], "platform");
    const wrapper = await mountApp(true);
    expect(wrapper.text()).toContain("catalog page");
    for (const label of ["Catalog", "Sources", "Not indexed", "Alice"]) {
      expect(wrapper.text()).toContain(label);
    }
    const menu = Array.from(document.body.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Alice"),
    ) as HTMLButtonElement;
    menu.click();
    await flushPromises();
    const signOutItem = Array.from(
      document.body.querySelectorAll('.v-list-item'),
    ).find((e) => e.textContent?.includes("Sign out")) as HTMLElement;
    expect(signOutItem).toBeDefined();
    signOutItem.click();
    await flushPromises();
    expect(signOut).toHaveBeenCalledTimes(1);
  });

  it("dev-login mode shows the DEV LOGIN chip as a status region", async () => {
    meRef.value = meGranted(["read"], "platform");
    authModeRef.value = "dev";
    const wrapper = await mountApp();
    const status = wrapper.find('[role="status"]');
    expect(status.exists()).toBe(true);
    expect(status.text()).toContain("DEV LOGIN");
  });

  it("no dev chip outside dev mode", async () => {
    meRef.value = meGranted(["read"], "platform");
    authModeRef.value = "oidc";
    const wrapper = await mountApp();
    expect(wrapper.text()).not.toContain("DEV LOGIN");
  });

  it("degraded backend config shows the configuration issue link to operators", async () => {
    healthPayload.value = { status: "degraded", database: "ok", auth: "dev", config: "invalid" };
    meRef.value = meGranted(["read", "operate"], "platform");
    const wrapper = await mountApp();
    expect(
      wrapper.find("[aria-label^='Configuration issue']").exists(),
    ).toBe(true);
  });
});
