/**
 * Ensure the Sources page requests poll jobs per namespace or per
 * registration, follows them to a result and refreshes, shows a failed
 * job with its error, blocks only the polled row while a request is on
 * its way,
 * shows the runner chips with the no-runner alert for a queued job, and
 * shows a refused request's detail and hint in the snackbar.
 */
import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import type { PollJob } from "@/types/sources";

import { baseSource, clickButton, mountView } from "../support/mountSourcesView";
import { namespaceRunner, pollJob } from "../support/pollJob";
import {
  getPollJob,
  listRunners,
  listSources,
  requestPoll,
  resetSourcesMocks,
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

describe("SourcesView polling", () => {
  beforeEach(() => {
    resetSourcesMocks();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    document.body.innerHTML = "";
  });

  it("requests one whole-namespace job on poll-all, shows it polling, " +
      "and refreshes once it is done", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockResolvedValue(pollJob());
    getPollJob.mockResolvedValue(pollJob({ state: "done" }));
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");

    expect(requestPoll).toHaveBeenCalledWith("platform", undefined);
    expect(wrapper.text()).toContain("Polling…");
    expect(listSources).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(1500);
    await flushPromises();

    expect(getPollJob).toHaveBeenCalledWith("platform", pollJob().id);
    expect(wrapper.text()).not.toContain("Polling…");
    expect(document.body.textContent).toContain(
      "Platform engineering: poll finished.",
    );
    expect(listSources).toHaveBeenCalledTimes(3);
  });

  it("requests the row's namespace id and registration on Poll now", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockResolvedValue(pollJob({ source_id: "central" }));
    getPollJob.mockResolvedValue(pollJob({ source_id: "central" }));
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll now");

    expect(requestPoll).toHaveBeenCalledTimes(1);
    expect(requestPoll).toHaveBeenCalledWith("platform", "central");
  });

  it("sends one request per operated namespace with pollable rows", async () => {
    viewState.readOnlyNamespaces = ["payments"];
    listSources.mockResolvedValue([
      baseSource,
      { ...baseSource, id: "second" },
      { ...baseSource, id: "ledger", namespace: "payments" },
    ]);
    requestPoll.mockResolvedValue(pollJob());
    getPollJob.mockResolvedValue(pollJob());
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");

    expect(requestPoll).toHaveBeenCalledTimes(1);
    expect(requestPoll).toHaveBeenCalledWith("platform", undefined);
  });

  it("sends a request for each operated namespace on poll-all", async () => {
    listSources.mockResolvedValue([
      baseSource,
      { ...baseSource, id: "ledger", namespace: "payments" },
    ]);
    requestPoll.mockImplementation((namespace: string) =>
      Promise.resolve(pollJob({ id: `job-${namespace}`, namespace })),
    );
    getPollJob.mockResolvedValue(pollJob());
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");

    expect(requestPoll.mock.calls.map((call) => call[0]).sort()).toEqual([
      "payments",
      "platform",
    ]);
  });

  it("shows a failed job with its error", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockResolvedValue(pollJob());
    getPollJob.mockResolvedValue(
      pollJob({
        state: "failed",
        error: { code: "runner_lost", message: "The runner stopped mid-job." },
      }),
    );
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll now");
    await vi.advanceTimersByTimeAsync(1500);
    await flushPromises();

    const shown = document.body.textContent;
    expect(shown).toContain("The poll failed.");
    expect(shown).toContain("The runner stopped before this poll finished");
    expect(shown).not.toContain("The runner stopped mid-job.");
    expect(shown).not.toContain("poll finished.");
  });

  it("shows the runner chip and the no-runner alert for a queued job", async () => {
    listSources.mockResolvedValue([baseSource]);
    listRunners.mockResolvedValue([
      namespaceRunner("none", [], { namespace: "platform" }),
    ]);
    requestPoll.mockResolvedValue(pollJob({ runner: "none" }));
    getPollJob.mockResolvedValue(pollJob({ runner: "none" }));
    const wrapper = await mountView();
    expect(wrapper.text()).toContain("Platform engineering: No runner");
    expect(wrapper.text()).not.toContain("the poll waits");

    listRunners.mockResolvedValue([
      namespaceRunner("none", [pollJob({ runner: "none" })], {
        namespace: "platform",
      }),
    ]);
    await clickButton(wrapper, "Poll now");

    // Below the table, so it does not push the buttons down.
    expect(wrapper.text().split("Poll now")[1]).toContain(
      "No runner for Platform engineering is checked in; the poll waits " +
        "until one starts.",
    );
  });

  it("shows the server detail and hint for a 503 config_unavailable", async () => {
    listSources.mockResolvedValue([baseSource]);
    const body = {
      detail: "the catalog file is not loaded",
      code: "config_unavailable",
      hint: "fix the file and restart the backend",
    };
    requestPoll.mockRejectedValue(new ApiError(503, body));
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");
    expect(document.body.textContent).toContain(body.detail);
    expect(document.body.textContent).toContain(
      "Fix the file and restart the backend",
    );

    await clickButton(wrapper, "Poll now");
    expect(document.body.textContent).toContain(body.detail);
  });

  it("blocks only the polled row while its request is on its way", async () => {
    listSources.mockResolvedValue([baseSource, { ...baseSource, id: "second" }]);
    let resolvePoll: (value: PollJob) => void = () => {};
    requestPoll.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolvePoll = resolve;
        }),
    );
    getPollJob.mockResolvedValue(pollJob());
    const wrapper = await mountView();

    const pollNowButton = wrapper
      .findAll("button")
      .find((btn) => btn.text().includes("Poll now"));
    await pollNowButton!.trigger("click");
    await flushPromises();

    const blocked = wrapper
      .findAll("button")
      .filter((btn) => btn.attributes("aria-disabled") === "true");
    expect(blocked.map((btn) => btn.element)).toEqual([pollNowButton!.element]);
    await pollNowButton!.trigger("click");
    expect(requestPoll).toHaveBeenCalledTimes(1);

    resolvePoll(pollJob({ source_id: "central" }));
    await flushPromises();
  });

  it("blocks Poll all and its rows while its request is on its way", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockReturnValue(new Promise(() => {}));
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");
    await clickButton(wrapper, "Poll all");
    await clickButton(wrapper, "Poll now");

    expect(requestPoll).toHaveBeenCalledTimes(1);
  });
});
