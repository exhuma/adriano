/** Golden pin of SourcesView: rows, problems, runner chips, errors. */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";

import { baseSource, mountView } from "../support/mountSourcesView";
import {
  listRunners,
  listSources,
  resetSourcesMocks,
  viewState,
} from "../support/sourcesViewMocks";
import { namespaceRunner } from "../support/pollJob";

vi.mock("@/api/sources", async () =>
  (await import("../support/sourcesViewMocks")).sourcesApiMock(),
);
vi.mock("@/composables/useAuth", async () =>
  (await import("../support/sourcesViewMocks")).authMock(),
);
vi.mock("vuetify", async (importOriginal) =>
  (await import("../support/sourcesViewMocks")).vuetifyMock(
    await importOriginal<Record<string, unknown>>(),
  ),
);

function alertText(wrapper: { findAll: (s: string) => { text: () => string }[] }) {
  return wrapper
    .findAll('[role="alert"]')
    .map((a) => a.text())
    .filter((t) => t !== "")
    .join(" | ");
}

describe("golden: SourcesView", () => {
  beforeEach(() => {
    resetSourcesMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    document.body.innerHTML = "";
  });

  it("renders a row with its registration columns and Never timestamps", async () => {
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();
    expect(wrapper.find("h1").text()).toBe("Sources");
    const headers = wrapper.findAll("thead th").map((th) => th.text());
    expect(headers).toEqual([
      "Registration",
      "Namespace",
      "Type",
      "Intake",
      "Published ref",
      "Status",
      "Last attempt",
      "Last success",
      "Not indexed",
      "Action",
    ]);
    const row = wrapper.find("tbody tr");
    expect(row.find("th").text()).toBe("central");
    expect(row.text()).toContain("filesystem");
    expect(row.text()).toContain("local");
    expect(row.text()).toContain("Never");
    expect(row.text()).toContain("Poll now");
  });

  it("empty list says nothing is configured", async () => {
    listSources.mockResolvedValue([]);
    const wrapper = await mountView();
    expect(wrapper.text()).toContain("No source registrations are configured yet.");
  });

  it("failed source: problems list for an operator, plain text with Details", async () => {
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        last_error: { problems: [{ code: "source_error", message: "boom" }] },
      },
    ]);
    const wrapper = await mountView();
    expect(wrapper.text()).toContain("Failed");
    const li = wrapper.find("li");
    expect(li.text()).toContain("Couldn't reach the source");
    expect(li.text()).toContain("Details: boom");
  });

  it("config error: operator sees the labelled problem, reader does not", async () => {
    const source = {
      ...baseSource,
      type: "gitlab",
      enabled: false,
      last_status: "disabled",
      config_error: "published_ref: bad",
      config_error_code: "invalid_published_ref",
    };
    listSources.mockResolvedValue([source]);
    let wrapper = await mountView();
    expect(wrapper.text()).toContain("The published ref setting is not valid");
    expect(wrapper.text()).toContain("Details: published_ref: bad");

    document.body.innerHTML = "";
    viewState.canOperate = false;
    wrapper = await mountView();
    expect(wrapper.text()).not.toContain("published_ref: bad");
    expect(wrapper.text()).toContain("Only operators can trigger polling");
  });

  it("shows the runner chip for a namespace", async () => {
    listSources.mockResolvedValue([baseSource]);
    listRunners.mockResolvedValue([namespaceRunner("none", [], { namespace: "platform" })]);
    const wrapper = await mountView();
    expect(wrapper.text()).toContain("Platform engineering: No runner");
  });

  it("a failing runner request leaves the table intact without chips", async () => {
    listSources.mockResolvedValue([baseSource]);
    listRunners.mockRejectedValue(new ApiError(500, null));
    const wrapper = await mountView();
    expect(wrapper.text()).toContain("central");
    expect(wrapper.text()).not.toContain("No runner");
    expect(alertText(wrapper)).toBe("");
  });

  it("forbidden: 'No access' with the server detail", async () => {
    listSources.mockRejectedValue(new ApiError(403, { detail: "need read" }));
    const wrapper = await mountView();
    const t = alertText(wrapper);
    expect(t).toContain("No access");
    expect(t).toContain("need read");
  });

  it("forbidden without detail: generic permission text", async () => {
    listSources.mockRejectedValue(new ApiError(403, null));
    const wrapper = await mountView();
    expect(alertText(wrapper)).toContain(
      "You don't have permission to do this. Ask an administrator for a role that grants it.",
    );
  });

  it("load failed with status, and without", async () => {
    listSources.mockRejectedValue(new ApiError(502, null));
    let wrapper = await mountView();
    let t = alertText(wrapper);
    expect(t).toContain("Couldn't load source status");
    expect(t).toContain(
      "Source status could not be loaded (status 502). Check your connection and try again.",
    );
    listSources.mockRejectedValue(new TypeError("x"));
    wrapper = await mountView();
    t = alertText(wrapper);
    expect(t).toContain(
      "Source status could not be loaded. Check your connection and try again.",
    );
  });

  it("Retry reloads and shows the rows", async () => {
    listSources.mockRejectedValueOnce(new ApiError(500, null));
    const wrapper = await mountView();
    listSources.mockResolvedValue([baseSource]);
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes("Retry"))!
      .trigger("click");
    await (await import("@vue/test-utils")).flushPromises();
    expect(wrapper.text()).toContain("central");
  });
});
