/** Golden pin of NotIndexedView and NotIndexedEntryView states. */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import vuetify from "@/plugins/vuetify";
import NotIndexedView from "@/views/NotIndexedView.vue";
import NotIndexedEntryView from "@/views/NotIndexedEntryView.vue";

const listNotIndexed = vi.fn();
const getNotIndexedEntry = vi.fn();
const listSources = vi.fn();
const getMe = vi.fn();

vi.mock("@/api/notIndexed", () => ({
  listNotIndexed: (...a: unknown[]) => listNotIndexed(...a),
  getNotIndexedEntry: (...a: unknown[]) => getNotIndexedEntry(...a),
}));
vi.mock("@/api/sources", () => ({
  listSources: (...a: unknown[]) => listSources(...a),
}));
vi.mock("@/api/auth", () => ({ getMe: (...a: unknown[]) => getMe(...a) }));

function alertText(wrapper: { findAll: (s: string) => { text: () => string }[] }) {
  return wrapper
    .findAll('[role="alert"]')
    .map((a) => a.text())
    .filter((t) => t !== "")
    .join(" | ");
}

const routes = (view: unknown, path: string) => [
  { path, component: view as object },
  { path: "/not-indexed", component: { template: "<div />" } },
  { path: "/not-indexed/entry", component: { template: "<div />" } },
  { path: "/spaces/:ns/records/:uuid", component: { template: "<div />" } },
];

async function mountList(path = "/not-indexed") {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: routes(NotIndexedView, "/not-indexed").filter(
      (r, i, all) => all.findIndex((x) => x.path === r.path) === i,
    ),
  });
  await router.push(path);
  await router.isReady();
  const wrapper = mount(NotIndexedView, { global: { plugins: [router, vuetify] } });
  await flushPromises();
  return { wrapper, router };
}

const QUERY = "?source_id=central&project=p&path=a.md&ref=main";
async function mountEntry() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/not-indexed", component: { template: "<div />" } },
      { path: "/not-indexed/entry", component: NotIndexedEntryView },
    ],
  });
  await router.push(`/not-indexed/entry${QUERY}`);
  await router.isReady();
  const wrapper = mount(NotIndexedEntryView, { global: { plugins: [router, vuetify] } });
  await flushPromises();
  return wrapper;
}

const item = {
  space: "platform",
  source_id: "central",
  source: "central",
  project: "p",
  path: "doc/0001-broken.md",
  ref: "main",
  origin: "sync",
  reasons: [{ severity: "error", code: "missing_uuid", message: "no uuid" }],
  holder_uuid: null,
  source_url: null,
  first_seen_at: "2026-01-01T00:00:00Z",
  last_seen_at: "2026-01-02T00:00:00Z",
  has_content: true,
};

describe("golden: NotIndexedView", () => {
  beforeEach(() => {
    listSources.mockResolvedValue([{ id: "central" }]);
  });
  afterEach(() => vi.resetAllMocks());

  it("lists entries", async () => {
    listNotIndexed.mockResolvedValue({ items: [item], total: 1, page: 1, page_size: 20 });
    const { wrapper } = await mountList();
    expect(wrapper.text()).toContain("doc/0001-broken.md");
    expect(wrapper.text()).toContain("central / p @ main");
    expect(wrapper.text()).toContain("The record has no UUID — no uuid");
    expect(wrapper.text()).toContain("Showing 1–1 of 1 document.");
  });

  it("empty: 'Every document is indexed'", async () => {
    listNotIndexed.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    const { wrapper } = await mountList();
    expect(wrapper.text()).toContain("Every document is indexed");
  });

  it("empty with a filter: 'No entries match your filters'", async () => {
    listNotIndexed.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    const { wrapper } = await mountList("/not-indexed?source=central");
    expect(wrapper.text()).toContain("No entries match your filters");
    expect(wrapper.text()).toContain("Clear filters");
  });

  it("loading text while pending", async () => {
    listNotIndexed.mockReturnValue(new Promise(() => {}));
    const { wrapper } = await mountList();
    // Shown only after a second.
    await vi.waitFor(
      () => expect(wrapper.text()).toContain("Loading the list…"),
      { timeout: 3000 },
    );
  });

  it("forbidden shows the server detail under the No access title", async () => {
    listNotIndexed.mockRejectedValue(new ApiError(403, { detail: "read permission required" }));
    const { wrapper } = await mountList();
    const t = alertText(wrapper);
    expect(t).toContain("No access");
    expect(t).toContain("read permission required");
    expect(t).not.toContain("Couldn't load the not-indexed list");
  });

  it("load failed with status / without", async () => {
    listNotIndexed.mockRejectedValue(new ApiError(500, null));
    const a = await mountList();
    expect(alertText(a.wrapper)).toContain(
      "The list could not be loaded (status 500). Check your connection and try again.",
    );
    listNotIndexed.mockRejectedValue(new TypeError("x"));
    const b = await mountList();
    expect(alertText(b.wrapper)).toContain(
      "The list could not be loaded. Check your connection and try again.",
    );
  });
});

describe("golden: NotIndexedEntryView", () => {
  afterEach(() => vi.resetAllMocks());

  it("shows the content and path", async () => {
    getNotIndexedEntry.mockResolvedValue({
      ...item,
      origin: "push",
      content: "# Broken",
    });
    const wrapper = await mountEntry();
    expect(wrapper.find("h1").text()).toBe("doc/0001-broken.md");
    expect(wrapper.find("pre").text()).toBe("# Broken");
  });

  it("404 reads as cleared on its own", async () => {
    getNotIndexedEntry.mockRejectedValue(new ApiError(404, null));
    const wrapper = await mountEntry();
    expect(wrapper.find("h2").text()).toBe("This entry is gone");
    expect(wrapper.text()).toContain("cleared on its own");
  });

  it("forbidden shows server detail; other failures generic text", async () => {
    getNotIndexedEntry.mockRejectedValue(new ApiError(403, { detail: "no read" }));
    const forbidden = alertText(await mountEntry());
    expect(forbidden).toContain("no read");
    expect(forbidden).toContain("No access");
    getNotIndexedEntry.mockRejectedValue(new ApiError(500, null));
    const t = alertText(await mountEntry());
    expect(t).toContain("Couldn't load this entry");
    // No status number here, unlike the list view.
    expect(t).toContain("The entry could not be loaded. Check your connection and try again.");
  });

  it("loading text while pending", async () => {
    getNotIndexedEntry.mockReturnValue(new Promise(() => {}));
    const wrapper = await mountEntry();
    // Shown only after a second.
    await vi.waitFor(
      () => expect(wrapper.text()).toContain("Loading the entry…"),
      { timeout: 3000 },
    );
  });
});
