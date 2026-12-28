/** Ensure the shared sign-in button starts the sign-in, for visitors only. */
import { mount } from "@vue/test-utils";
import { computed, ref } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SignInButton from "@/components/SignInButton.vue";
import vuetify from "@/plugins/vuetify";

const signedIn = ref(false);
const signIn = vi.fn();

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({ signedIn: computed(() => signedIn.value), signIn }),
}));

function mountButton() {
  return mount(SignInButton, { global: { plugins: [vuetify] } });
}

describe("SignInButton", () => {
  beforeEach(() => {
    signedIn.value = false;
    signIn.mockReset();
  });

  it("starts the sign-in", async () => {
    const wrapper = mountButton();

    await wrapper.find("button").trigger("click");

    expect(wrapper.text()).toBe("Sign in");
    expect(signIn).toHaveBeenCalledOnce();
  });

  it("renders nothing for a signed-in user", () => {
    signedIn.value = true;

    expect(mountButton().find("button").exists()).toBe(false);
  });
});
