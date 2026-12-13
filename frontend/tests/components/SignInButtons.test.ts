/**
 * Ensure the shared sign-in buttons offer the same two choices as the
 * sign-in screen -- "Sign in" for OIDC, "Dev sign-in" for the gated
 * dev login -- and vanish for a signed-in user or when the build
 * offers neither.
 */
import { mount } from "@vue/test-utils";
import { computed, ref } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SignInButtons from "@/components/SignInButtons.vue";
import vuetify from "@/plugins/vuetify";

const state = ref({ signedIn: false, oidc: true, dev: false });
const signInWithOidc = vi.fn();
const openDevLogin = vi.fn();

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    signedIn: computed(() => state.value.signedIn),
    oidcEnabled: state.value.oidc,
    devAuthEnabled: state.value.dev,
    signInWithOidc,
    openDevLogin,
  }),
}));

function mountButtons() {
  return mount(SignInButtons, { global: { plugins: [vuetify] } });
}

describe("SignInButtons", () => {
  beforeEach(() => {
    state.value = { signedIn: false, oidc: true, dev: false };
    signInWithOidc.mockReset();
    openDevLogin.mockReset();
  });

  it("starts the OIDC sign-in from the Sign in button", async () => {
    const wrapper = mountButtons();

    await wrapper.find("button").trigger("click");

    expect(wrapper.text()).toBe("Sign in");
    expect(signInWithOidc).toHaveBeenCalledOnce();
  });

  it("offers the dev sign-in when the build allows it", async () => {
    state.value = { signedIn: false, oidc: false, dev: true };
    const wrapper = mountButtons();

    await wrapper.find("button").trigger("click");

    expect(wrapper.text()).toBe("Dev sign-in");
    expect(openDevLogin).toHaveBeenCalledOnce();
  });

  it("renders nothing for a signed-in user", () => {
    state.value = { signedIn: true, oidc: true, dev: false };

    expect(mountButtons().find("button").exists()).toBe(false);
  });

  it("renders nothing when no sign-in method is available", () => {
    state.value = { signedIn: false, oidc: false, dev: false };

    expect(mountButtons().find("button").exists()).toBe(false);
  });
});
