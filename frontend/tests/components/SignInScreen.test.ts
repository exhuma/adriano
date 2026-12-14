/**
 * Ensure the signed-out screen offers only the sign-in methods that
 * are actually available (through the shared `SignInButtons`), never
 * renders the dev-login entry point when the dev-auth gate is off, and
 * gives every available sign-in action the primary colour.
 */
import { mount } from "@vue/test-utils";
import { computed, ref } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

import vuetify from "@/plugins/vuetify";
import SignInScreen from "@/components/SignInScreen.vue";

const state = ref({ oidc: true, dev: false });
const openDevLogin = vi.fn();

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    signedIn: computed(() => false),
    oidcEnabled: state.value.oidc,
    devAuthEnabled: state.value.dev,
    signInWithOidc: vi.fn(),
    openDevLogin,
  }),
}));

function mountScreen(props: Record<string, string> = {}) {
  return mount(SignInScreen, { props, global: { plugins: [vuetify] } });
}

describe("SignInScreen", () => {
  beforeEach(() => {
    state.value = { oidc: true, dev: false };
    openDevLogin.mockReset();
  });

  it("shows no dev-login entry point when the dev-auth gate is off", () => {
    const wrapper = mountScreen();

    expect(wrapper.text()).not.toContain("Dev sign-in");
    expect(wrapper.text()).toContain("Sign in");
  });

  it("offers dev sign-in only when the gate is on", async () => {
    state.value = { oidc: false, dev: true };
    const wrapper = mountScreen();

    expect(wrapper.text()).toContain("Dev sign-in");
    const devButton = wrapper
      .findAll("button")
      .find((btn) => btn.text() === "Dev sign-in");
    expect(devButton).toBeDefined();
    await devButton!.trigger("click");
    expect(openDevLogin).toHaveBeenCalledOnce();
  });

  it("explains when no sign-in method is available at all", () => {
    state.value = { oidc: false, dev: false };
    const wrapper = mountScreen();

    expect(wrapper.text()).toContain("No sign-in method is available");
  });

  it("gives both sign-in actions the primary colour", () => {
    state.value = { oidc: true, dev: true };
    const wrapper = mountScreen();

    const signInButton = wrapper
      .findAll("button")
      .find((btn) => btn.text() === "Sign in");
    const devButton = wrapper
      .findAll("button")
      .find((btn) => btn.text() === "Dev sign-in");

    // "flat" paints primary as the background.
    expect(signInButton!.classes()).toContain("bg-primary");
    expect(devButton!.classes()).toContain("bg-primary");
  });

  it("takes a heading and a reason for a page that needs a session", () => {
    const wrapper = mountScreen({
      heading: "Sign in to see this page",
      text: "Only for signed-in users.",
    });

    expect(wrapper.find("h1").text()).toBe("Sign in to see this page");
    expect(wrapper.text()).toContain("Only for signed-in users.");
    expect(wrapper.text()).not.toContain("Sign in to browse the decision catalog");
  });
});
