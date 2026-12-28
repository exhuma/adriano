/**
 * Ensure the signed-out screen offers the sign-in in the primary
 * colour and says why a page needs it.
 */
import { mount } from "@vue/test-utils";
import { computed } from "vue";
import { describe, expect, it, vi } from "vitest";

import vuetify from "@/plugins/vuetify";
import SignInScreen from "@/components/SignInScreen.vue";

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({ signedIn: computed(() => false), signIn: vi.fn() }),
}));

describe("SignInScreen", () => {
  it("takes a heading and a reason, next to a primary Sign in button", () => {
    const wrapper = mount(SignInScreen, {
      props: {
        heading: "Sign in to see this page",
        text: "Only for signed-in users.",
      },
      global: { plugins: [vuetify] },
    });

    expect(wrapper.find("h1").text()).toBe("Sign in to see this page");
    expect(wrapper.text()).toContain("Only for signed-in users.");
    expect(wrapper.text()).not.toContain("Sign in to browse the decision catalog");
    const button = wrapper.find("button");
    expect(button.text()).toBe("Sign in");
    // "flat" paints primary as the background.
    expect(button.classes()).toContain("bg-primary");
  });
});
