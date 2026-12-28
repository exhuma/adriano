/**
 * Ensure the Sources page tells readers how the sources are doing, and
 * lets managers start a sync and see what is wrong.
 */
import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import type { SourceOut } from "@/types/sources";

import { baseSource, clickButton, mountView } from "../support/mountSourcesView";
import {
  listSources,
  resetSourcesMocks,
  smAndDownRef,
  syncSource,
  viewState,
} from "../support/sourcesViewMocks";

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

/** The page with one source that differs from `baseSource`. */
async function mountWith(...changes: Partial<SourceOut>[]) {
  listSources.mockResolvedValue(changes.map((c) => ({ ...baseSource, ...c })));
  return mountView();
}

const NOT_ANSWERING = {
  code: "unreachable",
  subject: "",
  message: "git.example does not answer",
};

describe("SourcesView", () => {
  beforeEach(() => {
    resetSourcesMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = "";
  });

  it("shows a source with its space, kind, status and dates", async () => {
    const wrapper = await mountWith({
      last_status: "ok",
      stale: false,
      last_success_at: "2026-01-01T12:00:00Z",
      not_indexed_count: 2,
    });

    expect(wrapper.findAll("thead th").map((th) => th.text())).toEqual([
      "Source",
      "Space",
      "Kind",
      "Status",
      "Last sync",
      "Last success",
      "Not indexed",
      "Action",
    ]);
    const cells = wrapper.findAll("tbody td").map((td) => td.text());
    expect(wrapper.find("tbody th").text()).toBe("central");
    expect(cells.slice(0, 4)).toEqual([
      "Platform engineering",
      "GitLab",
      "OK",
      "Never",
    ]);
    expect(cells[4]).toContain("2026");
    const links = wrapper.findAll("tbody a").map((a) => a.attributes("href"));
    expect(links).toHaveLength(2);
    expect(links[0]).toBe("/spaces/platform/sources");
    expect(links[1]).toContain(baseSource.id);
  });

  it("moves space and kind below the name on a narrow screen", async () => {
    smAndDownRef.value = true;
    const wrapper = await mountWith({});

    expect(wrapper.findAll("thead th")).toHaveLength(6);
    expect(wrapper.find("tbody th").text()).toContain(
      "Platform engineering · GitLab",
    );
    expect(wrapper.text()).toContain("Sync now");
  });

  it("offers a sync only in the spaces the caller manages", async () => {
    viewState.readOnlySpaces = ["payments"];
    const wrapper = await mountWith({}, { id: "2", space: "payments" });

    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Sync now");
    expect(rows[1].text()).not.toContain("Sync now");
  });

  it("follows a sync until it is done", async () => {
    const wrapper = await mountWith({});
    syncSource.mockResolvedValue(undefined);
    listSources.mockResolvedValue([{ ...baseSource, activity: "queued" }]);

    await clickButton(wrapper, "Sync now");
    const queued = wrapper.text();
    listSources.mockResolvedValue([
      { ...baseSource, last_status: "ok", stale: false },
    ]);
    await vi.advanceTimersByTimeAsync(3000);
    await flushPromises();
    const calls = listSources.mock.calls.length;
    await vi.advanceTimersByTimeAsync(30_000);

    expect(syncSource).toHaveBeenCalledWith(
      expect.objectContaining({ space: "platform", id: baseSource.id }),
    );
    expect(queued).toContain("Sync queued");
    expect(wrapper.text()).toContain("OK");
    expect(wrapper.text()).not.toContain("Sync queued");
    expect(listSources).toHaveBeenCalledTimes(calls);
  });

  it("blocks only the button of the source that is read", async () => {
    const wrapper = await mountWith({}, { id: "2", name: "other" });
    listSources.mockResolvedValue([
      { ...baseSource, activity: "queued" },
      { ...baseSource, id: "2", name: "other" },
    ]);
    const button = (name: string) =>
      wrapper.get(`button[aria-label="Sync ${name} now"]`);

    await clickButton(wrapper, "Sync now");
    const atOnce = button("central").classes("v-btn--loading");
    await button("central").trigger("click");
    await vi.advanceTimersByTimeAsync(1000);

    expect(syncSource).toHaveBeenCalledTimes(1);
    expect(button("central").attributes("aria-disabled")).toBe("true");
    expect(button("central").attributes("disabled")).toBeUndefined();
    expect(atOnce).toBe(false);
    expect(button("central").classes("v-btn--loading")).toBe(true);
    expect(button("other").attributes("aria-disabled")).toBeUndefined();
  });

  it("says when a sync can't be started, until dismissed", async () => {
    const wrapper = await mountWith({});
    syncSource.mockRejectedValue(new ApiError(500, null));

    await clickButton(wrapper, "Sync now");
    const text = document.body.textContent;

    expect(text).toContain("The sync of central could not be started");
  });

  it("says when no runner takes the sync", async () => {
    const wrapper = await mountWith({
      activity: "queued",
      waiting_for_runner: true,
    });

    expect(wrapper.text()).toContain("Waiting for a runner");
  });

  it("shows managers what is wrong", async () => {
    const wrapper = await mountWith({
      last_status: "failed",
      problems: [
        NOT_ANSWERING,
        ...Array.from({ length: 6 }, (_, n) => ({
          code: "bad_yaml",
          subject: `platform/${n}.md`,
          message: "not readable",
        })),
      ],
    });

    const items = wrapper.findAll("li").map((li) => li.text());
    expect(items).toHaveLength(6);
    expect(items[0]).toBe("git.example does not answer");
    expect(items[1]).toBe("platform/0.md: not readable");
    expect(items[5]).toBe("and 2 more");
  });

  it("tells readers only that there is a problem", async () => {
    viewState.canManage = false;
    const wrapper = await mountWith({ last_status: "failed", problems: null });

    expect(wrapper.text()).toContain("Failed");
    expect(wrapper.text()).toContain("The managers of this space can see");
    expect(wrapper.text()).not.toContain("Sync now");
  });

  it("says when there are no sources", async () => {
    const wrapper = await mountWith();

    expect(wrapper.text()).toContain("No sources yet");
  });

  it.each([
    [new ApiError(403, { detail: "need read" }), ["No access", "need read"]],
    [
      new ApiError(502, null),
      [
        "Couldn't load the sources",
        "The sources could not be loaded (status 502).",
      ],
    ],
  ])("says why the page can't be loaded, and tries again", async (error, texts) => {
    listSources.mockRejectedValueOnce(error);
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();
    for (const text of texts) {
      expect(wrapper.text()).toContain(text);
    }

    await clickButton(wrapper, "Retry");

    expect(wrapper.text()).toContain("central");
  });
});
