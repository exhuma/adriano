/**
 * Ensure the signed-out screen offers only the sign-in methods that
 * are actually available, never renders the dev-login entry point
 * when the dev-auth gate is off, and gives every available sign-in
 * action the primary colour.
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import vuetify from "@/plugins/vuetify";
import SignInScreen from "@/components/SignInScreen.vue";

describe("SignInScreen", () => {
  it("shows no dev-login entry point when the dev-auth gate is off", () => {
    const wrapper = mount(SignInScreen, {
      props: { oidcAvailable: true, devAuthAvailable: false },
      global: { plugins: [vuetify] },
    });

    expect(wrapper.text()).not.toContain("Dev sign-in");
    expect(wrapper.text()).toContain("Sign in");
  });

  it("offers dev sign-in only when the gate is on", async () => {
    const wrapper = mount(SignInScreen, {
      props: { oidcAvailable: false, devAuthAvailable: true },
      global: { plugins: [vuetify] },
    });

    expect(wrapper.text()).toContain("Dev sign-in");
    const devButton = wrapper
      .findAll("button")
      .find((btn) => btn.text() === "Dev sign-in");
    expect(devButton).toBeDefined();
    await devButton!.trigger("click");
    expect(wrapper.emitted("open-dev-login")).toBeTruthy();
  });

  it("explains when no sign-in method is available at all", () => {
    const wrapper = mount(SignInScreen, {
      props: { oidcAvailable: false, devAuthAvailable: false },
      global: { plugins: [vuetify] },
    });

    expect(wrapper.text()).toContain("No sign-in method is available");
  });

  it("gives both sign-in actions the primary colour", () => {
    const wrapper = mount(SignInScreen, {
      props: { oidcAvailable: true, devAuthAvailable: true },
      global: { plugins: [vuetify] },
    });

    const signInButton = wrapper
      .findAll("button")
      .find((btn) => btn.text() === "Sign in");
    const devButton = wrapper
      .findAll("button")
      .find((btn) => btn.text() === "Dev sign-in");

    // "flat" paints primary as the background, "tonal" paints it as
    // the (lower-emphasis) text/tint colour -- both are the Vuetify
    // classes for `color="primary"` under their respective variants.
    expect(signInButton!.classes()).toContain("bg-primary");
    expect(devButton!.classes()).toContain("text-primary");
  });

  it("takes a heading and a reason for a page that needs a session", () => {
    const wrapper = mount(SignInScreen, {
      props: {
        oidcAvailable: true,
        devAuthAvailable: false,
        heading: "Sign in to see this page",
        text: "Only for signed-in users.",
      },
      global: { plugins: [vuetify] },
    });

    expect(wrapper.find("h1").text()).toBe("Sign in to see this page");
    expect(wrapper.text()).toContain("Only for signed-in users.");
    expect(wrapper.text()).not.toContain("Sign in to browse the decision catalog");
  });
});
