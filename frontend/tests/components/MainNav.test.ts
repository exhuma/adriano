/**
 * Ensure the main navigation on a narrow bar keeps the open page
 * visible and links the pages that do not fit from its "More" menu.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import MainNav from "@/components/MainNav.vue";
import vuetify from "@/plugins/vuetify";

const empty = { template: "<p />" };

const pages = [
  { title: "Catalog", to: "/" },
  { title: "Sources", to: "/sources" },
  { title: "Not indexed", to: "/not-indexed" },
];

describe("MainNav", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.body.innerHTML = "";
  });

  it("keeps the open page visible and lists the others under More", async () => {
    // jsdom has no layout: every part is 50 wide and the bar has room
    // for two of them.
    const measure: (() => void)[] = [];
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(callback: () => void) {
          measure.push(callback);
        }
        observe(): void {}
        unobserve(): void {}
        disconnect(): void {}
      },
    );
    vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(110);
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(
      new DOMRect(0, 0, 50, 20),
    );
    const router = createRouter({
      history: createMemoryHistory(),
      routes: pages.map(({ to }) => ({ path: to, component: empty })),
    });
    await router.push("/sources");
    const wrapper = mount(MainNav, {
      props: { pages },
      global: { plugins: [router, vuetify] },
      attachTo: document.body,
    });
    measure[0]!();
    await flushPromises();

    const visible = wrapper.findAll("nav > .part").map((part) => part.text());
    expect(visible).toEqual(["Sources", "More"]);

    await wrapper.find("nav > .part button").trigger("click");
    const links = [...document.querySelectorAll(".v-overlay a")].map((link) => [
      link.textContent,
      link.getAttribute("href"),
    ]);
    expect(links).toEqual([
      ["Catalog", "/"],
      ["Not indexed", "/not-indexed"],
    ]);
  });

  it.each([
    ["/spaces/docs/people", "Spaces"],
    ["/spaces/docs/records/1", undefined],
    ["/sources", "Sources"],
  ])("marks for %s the page %s as the current one", async (path, current) => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: ["/", "/sources", "/not-indexed", "/spaces", path].map(
        (known) => ({ path: known, component: empty }),
      ),
    });
    await router.push(path);
    const wrapper = mount(MainNav, {
      props: { pages: [...pages, { title: "Spaces", to: "/spaces" }] },
      global: { plugins: [router, vuetify] },
    });

    const marked = wrapper.findAll("nav > .part .v-btn--active");
    expect(marked.map((link) => link.text())).toEqual(current ? [current] : []);
  });
});
