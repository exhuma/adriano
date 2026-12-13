/**
 * Ensure the 404 route page shows a server-provided hint, with the
 * Sign in button for a signed-out visitor, and stays plain without one.
 */
import { mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { describe, expect, it, vi } from "vitest";

import vuetify from "@/plugins/vuetify";
import NotFoundView from "@/views/NotFoundView.vue";

vi.mock("@/config", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/config")>()),
  oidcEnabled: true,
}));

function mountPage(hint?: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: "/", component: { template: "<div />" } }],
  });
  return mount(NotFoundView, {
    props: { hint },
    global: { plugins: [router, vuetify] },
  });
}

describe("NotFoundView", () => {
  it("shows the hint with a Sign in button for a signed-out visitor", () => {
    const wrapper = mountPage("sign in to see more");

    expect(wrapper.text()).toContain("Page not found");
    expect(wrapper.text()).toContain("sign in to see more");
    expect(wrapper.findAll("button").map((b) => b.text())).toContain("Sign in");
  });

  it("shows no hint and no Sign in button without one", () => {
    const wrapper = mountPage();

    expect(wrapper.text()).toContain("Page not found");
    expect(wrapper.findAll("button")).toHaveLength(0);
  });
});
