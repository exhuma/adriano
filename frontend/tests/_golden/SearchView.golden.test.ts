/** Golden pin of SearchView's user-visible states and URL sync. */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter, type Router } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import vuetify from "@/plugins/vuetify";
import { useMe } from "@/composables/useMe";
import SearchView from "@/views/SearchView.vue";
import type { SearchPage } from "@/types/records";

const searchRecords = vi.fn();
const getMe = vi.fn();
const getFacets = vi.fn();

vi.mock("@/api/auth", () => ({
  getMe: (...args: unknown[]) => getMe(...args),
}));
vi.mock("@/api/records", () => ({
  searchRecords: (...args: unknown[]) => searchRecords(...args),
  getFacets: (...args: unknown[]) => getFacets(...args),
}));

async function mountAt(path = "/") {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: SearchView },
      { path: "/spaces/:ns/records/:uuid", component: { template: "<div />" } },
    ],
  });
  await router.push(path);
  await router.isReady();
  const wrapper = mount(SearchView, { global: { plugins: [router, vuetify] } });
  await flushPromises();
  return { router, wrapper };
}

/** Text of every alert region (empty live regions contribute nothing). */
function alertText(wrapper: { findAll: (s: string) => { text: () => string }[] }) {
  return wrapper
    .findAll('[role="alert"]')
    .map((a) => a.text())
    .filter((t) => t !== "")
    .join(" | ");
}

function hit(uuid: string, title: string) {
  return {
    space: "platform",
    adr_uuid: uuid,
    title,
    kind: "published",
    record_kind: "decision",
    state: "published",
    draft: false,
    decision_date: "2024-01-02",
    project: "platform",
    source_id: "central",
    source: "central",
    path: "doc/x.md",
    ref: "main",
    approval_state: "accepted",
    needs_approval: false,
    issue_counts: { error: 0, warning: 0 },
    erratum_target_title: null,
    erratum_target_resolved: null,
    snippet: null,
  };
}

describe("golden: SearchView", () => {
  beforeEach(() => {
    useMe().clear();
    getFacets.mockResolvedValue({ spaces: [], sources: [] });
  });
  afterEach(() => {
    vi.resetAllMocks();
  });

  it("lists results with the count summary", async () => {
    const page = {
      items: [hit("a1", "Use PostgreSQL"), hit("a2", "Use gRPC")],
      total: 2,
      page: 1,
      page_size: 20,
    } as unknown as SearchPage;
    searchRecords.mockResolvedValue(page);
    const { wrapper } = await mountAt("/");
    expect(wrapper.find("h1").text()).toBe("Search the ADR catalog");
    expect(wrapper.text()).toContain("Use PostgreSQL");
    expect(wrapper.text()).toContain("Use gRPC");
    expect(wrapper.text()).toContain("Showing 1–2 of 2 records.");
  });

  it("shows the catalog-empty state without filters", async () => {
    searchRecords.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    const { wrapper } = await mountAt("/");
    expect(wrapper.find("h2").text()).toBe("No indexed records yet");
  });

  it("shows the no-matches state with a query", async () => {
    searchRecords.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    const { wrapper } = await mountAt("/?q=zzz");
    expect(wrapper.text()).toContain("No matches for your filters");
    expect(wrapper.text()).toContain("Clear search and filters");
  });

  it("shows the loading state while the fetch is pending", async () => {
    searchRecords.mockReturnValue(new Promise(() => {}));
    const { wrapper } = await mountAt("/");
    expect(wrapper.text()).not.toContain("No indexed records yet");
    expect(alertText(wrapper)).toBe("");
    // Shown only after a second.
    await vi.waitFor(
      () => expect(wrapper.text()).toContain("Searching the catalog…"),
      { timeout: 3000 },
    );
  });

  it("forbidden: 'No access' title with the server detail", async () => {
    searchRecords.mockRejectedValue(
      new ApiError(403, { detail: "the 'read' permission is required" }),
    );
    const { wrapper } = await mountAt("/");
    const alert = { text: () => alertText(wrapper) };
    expect(alert.text()).toContain("No access");
    expect(alert.text()).toContain("the 'read' permission is required");
    expect(alert.text()).toContain("Retry");
  });

  it("forbidden without detail uses the generic permission text", async () => {
    searchRecords.mockRejectedValue(new ApiError(403, null));
    const { wrapper } = await mountAt("/");
    expect(alertText(wrapper)).toContain(
      "You don't have permission to do this. Ask an administrator for a role that grants it.",
    );
  });

  it("load failed (ApiError): names the status", async () => {
    searchRecords.mockRejectedValue(new ApiError(500, null));
    const { wrapper } = await mountAt("/");
    const alert = { text: () => alertText(wrapper) };
    expect(alert.text()).toContain("Couldn't load search results");
    expect(alert.text()).toContain(
      "The catalog could not be searched (status 500). Check your connection and try again.",
    );
  });

  it("load failed (network): generic text without a status", async () => {
    searchRecords.mockRejectedValue(new TypeError("Failed to fetch"));
    const { wrapper } = await mountAt("/");
    const alert = { text: () => alertText(wrapper) };
    expect(alert.text()).toContain(
      "The catalog could not be searched. Check your connection and try again.",
    );
    expect(alert.text()).not.toContain("status");
  });

  it("Retry re-runs the search and shows results", async () => {
    searchRecords.mockRejectedValueOnce(new ApiError(500, null));
    const { wrapper } = await mountAt("/");
    searchRecords.mockResolvedValue({
      items: [hit("a1", "Recovered")],
      total: 1,
      page: 1,
      page_size: 20,
    });
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes("Retry"))!
      .trigger("click");
    await flushPromises();
    expect(wrapper.text()).toContain("Recovered");
    expect(alertText(wrapper)).toBe("");
  });

  it("reads filters and sort from the URL into the search call", async () => {
    searchRecords.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    await mountAt(
      "/?q=db&space=platform&space=payments&source=central&project=p&state=candidate&needs_approval=true&sort=recent&page=3",
    );
    expect(searchRecords).toHaveBeenCalledTimes(1);
    expect(searchRecords.mock.calls[0][0]).toMatchObject({
      q: "db",
      space: ["platform", "payments"],
      source_id: "central",
      project: "p",
      state: "candidate",
      needs_approval: true,
      sort: "recent",
      page: 3,
      page_size: 20,
    });
  });

  it("omits default sort and falls back for invalid page/sort", async () => {
    searchRecords.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    await mountAt("/?sort=relevance&page=-4");
    const params = searchRecords.mock.calls[0][0];
    expect(params.sort).toBeUndefined();
    expect(params.page).toBe(1);
    expect(params.q).toBeUndefined();
  });

  it("clearing via the empty-state action drops q from the URL", async () => {
    searchRecords.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 });
    const { wrapper, router } = await mountAt("/?q=zzz");
    vi.useFakeTimers();
    try {
      await wrapper
        .findAll("button")
        .find((b) => b.text().includes("Clear search and filters"))!
        .trigger("click");
      await vi.advanceTimersByTimeAsync(2000);
    } finally {
      vi.useRealTimers();
    }
    await flushPromises();
    expect(router.currentRoute.value.query.q).toBeUndefined();
  });

  it("shows the needs-approval chip and summary wording from the URL", async () => {
    searchRecords.mockResolvedValue({
      items: [hit("a1", "One")],
      total: 1,
      page: 1,
      page_size: 20,
    });
    const { wrapper } = await mountAt("/?needs_approval=true");
    expect(wrapper.text()).toContain("Showing 1–1 of 1 record that needs approval.");
  });
});
