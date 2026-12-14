/**
 * Ensure "Poll all"/"Poll now" render only for callers with the
 * `operate` permission (otherwise a short explanation), that a
 * successful poll shows a snackbar and refreshes the status a few
 * times, and that poll/list errors (403/404/409/503) are shown with
 * actionable text. Also covers: one status chip per row with staleness as
 * secondary text, a
 * default-size "Poll now", the problem/recovery sub-row, the
 * tooltip/screen-reader-accessible absolute dates, and the "Only
 * operators…" hint sitting below the table rather than above it.
 * Also covers the Batch A4 follow-up (P11-R-11/R-21): the Type/
 * Intake/Published-ref columns folding into the Registration cell
 * below the `sm` breakpoint so the Action column stays reachable
 * without horizontal scroll, and the date tooltips becoming
 * keyboard-focusable.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import StatusChip from "@/components/StatusChip.vue";
import vuetify from "@/plugins/vuetify";
import SourcesView from "@/views/SourcesView.vue";
import type { PollJob, SourceOut } from "@/types/sources";

const listSources = vi.fn();
const requestPoll = vi.fn();
const getPollJob = vi.fn();
const listRunners = vi.fn();
let canOperate = true;
/** Namespaces the caller reads but does not operate (`canOperate` true). */
let readOnlyNamespaces: string[] = [];

vi.mock("@/api/sources", () => ({
  listSources: (...args: unknown[]) => listSources(...args),
  requestPoll: (...args: unknown[]) => requestPoll(...args),
  getPollJob: (...args: unknown[]) => getPollJob(...args),
  listRunners: (...args: unknown[]) => listRunners(...args),
}));

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    can: (permission: string, namespace: string) =>
      permission === "operate" && canOperate && !readOnlyNamespaces.includes(namespace),
    canAnywhere: (permission: string) => permission === "operate" && canOperate,
    namespaceTitle: (namespace: string) =>
      ({ platform: "Platform engineering", payments: "Payments" })[namespace] ??
      namespace,
  }),
}));

// `SourcesView.vue` reads the breakpoint via Vuetify's `useDisplay()`,
// which under jsdom always resolves against a real `window` size
// rather than anything a test can easily resize (same approach as
// `tests/App.test.ts`). Mock only `useDisplay` on the "vuetify"
// package entry and drive it with a plain ref the narrow-width tests
// below can flip; every other test leaves it `false`, matching the
// default (wide) jsdom viewport.
const smAndDownRef = ref(false);
vi.mock("vuetify", async (importOriginal) => {
  const actual = await importOriginal<typeof import("vuetify")>();
  return { ...actual, useDisplay: () => ({ smAndDown: smAndDownRef }) };
});

const baseSource: SourceOut = {
  id: "central",
  namespace: "platform",
  not_indexed_count: 0,
  type: "filesystem",
  intake: ["poll"],
  published_ref: "local",
  enabled: true,
  config_error: null,
  config_error_code: null,
  last_attempt_at: null,
  last_success_at: null,
  last_status: "never",
  last_error: null,
  stale: true,
};

function job(overrides: Partial<PollJob> = {}): PollJob {
  return {
    id: "00000000-0000-0000-0000-000000000001",
    namespace: "platform",
    source_id: null,
    trigger: "api",
    state: "pending",
    requested_at: "2026-01-01T00:00:00Z",
    started_at: null,
    finished_at: null,
    requested_by_display: "Alice",
    outcome: [],
    error: null,
    runner: "ok",
    ...overrides,
  };
}

async function clickButton(
  wrapper: Awaited<ReturnType<typeof mountView>>,
  label: string,
) {
  await wrapper
    .findAll("button")
    .find((btn) => btn.text().includes(label))!
    .trigger("click");
  await flushPromises();
}

async function mountView() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/not-indexed", component: { template: "<div />" } },
    ],
  });
  const wrapper = mount(SourcesView, {
    global: { plugins: [vuetify, router] },
    // The snackbar teleports its content to `document.body`; attach
    // there so its text is reachable via `document.body.textContent`.
    attachTo: document.body,
  });
  await flushPromises();
  return wrapper;
}

describe("SourcesView", () => {
  beforeEach(() => {
    canOperate = true;
    readOnlyNamespaces = [];
    smAndDownRef.value = false;
    listSources.mockReset();
    requestPoll.mockReset();
    getPollJob.mockReset();
    listRunners.mockReset();
    listRunners.mockResolvedValue([]);
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
    document.body.innerHTML = "";
  });

  it("shows Poll all and per-row Poll now for an operator", async () => {
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();

    expect(wrapper.text()).toContain("Poll all");
    expect(wrapper.text()).toContain("Poll now");
    expect(wrapper.text()).not.toContain("Only operators can trigger polling");
  });

  it("hides poll controls and explains who can poll for a reader", async () => {
    canOperate = false;
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();

    expect(wrapper.text()).not.toContain("Poll all");
    expect(wrapper.text()).not.toContain("Poll now");
    expect(wrapper.text()).toContain("Only operators can trigger polling");
  });

  describe("the action cell", () => {
    const manual: SourceOut = {
      ...baseSource,
      id: "manual",
      intake: ["push"],
    };

    it("shows Poll now, and not Not pollable, for a pollable row " +
        "without a job", async () => {
      listSources.mockResolvedValue([baseSource]);
      const wrapper = await mountView();

      expect(wrapper.text()).toContain("Poll now");
      expect(wrapper.text()).not.toContain("Not pollable");
    });

    it("says Not pollable for an operator on a row that is not polled",
      async () => {
        listSources.mockResolvedValue([manual]);
        const wrapper = await mountView();

        expect(wrapper.text()).toContain("Not pollable");
        expect(wrapper.text()).not.toContain("Poll now");
      });

    it("shows a dash for a caller who cannot operate the row", async () => {
      readOnlyNamespaces = ["platform"];
      listSources.mockResolvedValue([baseSource, manual]);
      const wrapper = await mountView();

      const cells = wrapper.findAll("tbody tr").map((tr) => tr.findAll("td").at(-1)!.text());
      expect(cells).toEqual(["—", "—"]);
    });
  });

  it("requests one whole-namespace job on poll-all, shows it queued, " +
      "and refreshes once it is done", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job({ state: "done" }));
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");

    expect(requestPoll).toHaveBeenCalledWith("platform", undefined);
    expect(wrapper.text()).toContain("Queued");
    expect(listSources).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(1500);
    await flushPromises();

    expect(getPollJob).toHaveBeenCalledWith("platform", job().id);
    expect(wrapper.text()).toContain("Done");
    expect(listSources).toHaveBeenCalledTimes(3);
  });

  it("requests the row's namespace id and registration on Poll now", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockResolvedValue(job({ source_id: "central" }));
    getPollJob.mockResolvedValue(job({ source_id: "central" }));
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll now");

    expect(requestPoll).toHaveBeenCalledTimes(1);
    expect(requestPoll).toHaveBeenCalledWith("platform", "central");
  });

  it("sends one request per operated namespace with pollable rows", async () => {
    readOnlyNamespaces = ["payments"];
    listSources.mockResolvedValue([
      baseSource,
      { ...baseSource, id: "second" },
      { ...baseSource, id: "ledger", namespace: "payments" },
    ]);
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job());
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
      Promise.resolve(job({ id: `job-${namespace}`, namespace })),
    );
    getPollJob.mockResolvedValue(job());
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");

    expect(requestPoll.mock.calls.map((call) => call[0]).sort()).toEqual([
      "payments",
      "platform",
    ]);
  });

  it("shows a failed job with its error", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(
      job({
        state: "failed",
        error: { code: "runner_lost", message: "The runner stopped mid-job." },
      }),
    );
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll now");
    await vi.advanceTimersByTimeAsync(1500);
    await flushPromises();

    expect(wrapper.text()).toContain("Failed");
    expect(wrapper.text()).toContain("The runner stopped mid-job.");
  });

  it("shows the runner chip and the no-runner alert for a queued job", async () => {
    listSources.mockResolvedValue([baseSource]);
    listRunners.mockResolvedValue([
      {
        namespace: "platform",
        expected: true,
        state: "none",
        runner: null,
        jobs: [],
      },
    ]);
    requestPoll.mockResolvedValue(job({ runner: "none" }));
    getPollJob.mockResolvedValue(job({ runner: "none" }));
    const wrapper = await mountView();
    expect(wrapper.text()).toContain("Platform engineering: No runner");
    expect(wrapper.text()).not.toContain("the poll waits");

    listRunners.mockResolvedValue([
      {
        namespace: "platform",
        expected: true,
        state: "none",
        runner: null,
        jobs: [job({ runner: "none" })],
      },
    ]);
    await clickButton(wrapper, "Poll now");

    expect(wrapper.text()).toContain(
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

  it("explains a 409 not_pollable with the server's words", async () => {
    listSources.mockResolvedValue([baseSource]);
    requestPoll.mockRejectedValue(
      new ApiError(409, { detail: "nothing is pollable", code: "not_pollable" }),
    );
    const wrapper = await mountView();

    await clickButton(wrapper, "Poll all");

    expect(document.body.textContent).toContain("nothing is pollable");
  });

  it("shows a friendly no-access message on a 403 from the list request", async () => {
    listSources.mockRejectedValue(
      new ApiError(403, {
        detail: "the 'read' permission is required; ask an administrator",
        code: "permission_required",
      }),
    );
    const wrapper = await mountView();

    expect(wrapper.text()).toContain("No access");
    expect(wrapper.text()).toContain("ask an administrator");
  });

  it("renders a problems[] last_error as plain-language text, " +
    "keeping the raw message as Details", async () => {
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        last_error: {
          problems: [
            { code: "source_error", message: "fake source is down" },
            { code: "fetch_failed", message: "could not fetch a.md" },
          ],
        },
      },
    ]);
    const wrapper = await mountView();

    const items = wrapper.findAll("li");
    expect(items).toHaveLength(2);
    expect(items[0].text()).toContain("Couldn't reach the source");
    expect(items[0].text()).toContain("Details: fake source is down");
    expect(items[1].text()).toContain("Couldn't fetch a changed file");
    expect(items[1].text()).toContain("Details: could not fetch a.md");
    expect(wrapper.text()).not.toContain("{");
  });

  it("hides problem/recovery detail from a reader, keeping status " +
    "and dates", async () => {
    canOperate = false;
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        last_attempt_at: "2026-01-01T00:00:00Z",
        last_error: {
          problems: [{ code: "source_error", message: "fake source is down" }],
        },
      },
    ]);
    const wrapper = await mountView();

    expect(wrapper.text()).toContain("Failed");
    expect(wrapper.find("li").exists()).toBe(false);
    expect(wrapper.text()).not.toContain("fake source is down");
    expect(wrapper.text()).not.toContain("Couldn't reach the source");
  });

  it("renders a source_error last_error shape as plain text", async () => {
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        last_error: { source_error: "connection refused" },
      },
    ]);
    const wrapper = await mountView();

    expect(wrapper.text()).toContain("connection refused");
    expect(wrapper.text()).not.toContain("{");
  });

  it("never renders raw JSON for an unrecognised last_error shape", async () => {
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        last_error: { weird: { nested: true } },
      },
    ]);
    const wrapper = await mountView();

    expect(wrapper.text()).toContain("See server logs (details unavailable).");
    expect(wrapper.text()).not.toContain("{");
    expect(wrapper.text()).not.toContain("weird");
  });

  it("disables Poll now on a row while its request is on its way", async () => {
    listSources.mockResolvedValue([baseSource]);
    let resolvePoll: (value: PollJob) => void = () => {};
    requestPoll.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolvePoll = resolve;
        }),
    );
    getPollJob.mockResolvedValue(job());
    const wrapper = await mountView();

    const pollNowButton = wrapper
      .findAll("button")
      .find((btn) => btn.text().includes("Poll now"));
    await pollNowButton!.trigger("click");
    await flushPromises();

    expect(pollNowButton!.attributes("disabled")).not.toBeUndefined();

    resolvePoll(job({ source_id: "central" }));
    await flushPromises();
  });

  it("shows exactly one status chip per row, with staleness as " +
    "secondary text rather than a second chip (O-01)", async () => {
    listSources.mockResolvedValue([
      { ...baseSource, enabled: false, last_status: "disabled", stale: true },
    ]);
    const wrapper = await mountView();

    expect(wrapper.findAllComponents(StatusChip)).toHaveLength(1);
    const chipText = wrapper.findComponent(StatusChip).text();
    expect(chipText).toBe("Disabled");
    expect(chipText).not.toContain("stale");
    expect(wrapper.text()).toContain("Stale");
  });

  it("renders the problem/recovery detail as a full-width sub-row " +
    "under the failing source, not a same-row column (O-03)", async () => {
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        stale: false,
        last_error: {
          problems: [{ code: "source_error", message: "fake source is down" }],
        },
      },
    ]);
    const wrapper = await mountView();

    const rows = wrapper.findAll("tbody > tr");
    expect(rows.length).toBe(2);
    expect(rows[0].text()).not.toContain("fake source is down");
    expect(rows[1].text()).toContain("fake source is down");
    const subRowCell = rows[1].find("td");
    expect(subRowCell.attributes("colspan")).toBe("10");
  });

  it("labels a config error by its stable code for an operator, " +
    "keeping the raw text as Details (R-10)", async () => {
    listSources.mockResolvedValue([
      {
        ...baseSource,
        type: "gitlab",
        enabled: false,
        last_status: "disabled",
        config_error: "published_ref: GL_REF is not a branch",
        config_error_code: "invalid_published_ref",
      },
    ]);
    const wrapper = await mountView();

    const rows = wrapper.findAll("tbody > tr");
    expect(rows).toHaveLength(2);
    expect(rows[1].text()).toContain(
      "The published ref setting is not valid",
    );
    expect(rows[1].text()).toContain("Details: published_ref: GL_REF");
  });

  it("hides a config error from a reader", async () => {
    canOperate = false;
    listSources.mockResolvedValue([
      {
        ...baseSource,
        enabled: false,
        last_status: "disabled",
        config_error: "published_ref: GL_REF is not a branch",
        config_error_code: "invalid_published_ref",
      },
    ]);
    const wrapper = await mountView();

    expect(wrapper.text()).not.toContain("GL_REF");
    expect(wrapper.text()).not.toContain("published ref");
  });

  it("does not add a problem sub-row for a healthy source", async () => {
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();

    expect(wrapper.findAll("tbody > tr")).toHaveLength(1);
  });

  it("shows the absolute date in a tooltip and to screen readers, " +
    "not as a second visible line (O-03)", async () => {
    listSources.mockResolvedValue([
      { ...baseSource, last_attempt_at: "2026-01-01T00:00:00Z" },
    ]);
    const wrapper = await mountView();

    const srOnly = wrapper.find(".d-sr-only");
    expect(srOnly.exists()).toBe(true);
    expect(srOnly.text()).toContain("2026");
    const tooltip = wrapper.findComponent({ name: "VTooltip" });
    expect(tooltip.exists()).toBe(true);
    expect(tooltip.props("text")).toContain("2026");
  });

  it("renders Poll now at the default size with the primary colour (O-02)", async () => {
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();

    const pollNowButton = wrapper
      .findAllComponents({ name: "VBtn" })
      .find((btn) => btn.text().includes("Poll now"));
    expect(pollNowButton!.props("size")).toBe("default");
    expect(pollNowButton!.props("color")).toBe("primary");
  });

  it("shows the operator hint below the table, not above it (O-04)", async () => {
    canOperate = false;
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();

    const html = wrapper.html();
    const tableIndex = html.indexOf("Registration");
    const hintIndex = html.indexOf("Only operators can trigger polling");
    expect(tableIndex).toBeGreaterThan(-1);
    expect(hintIndex).toBeGreaterThan(tableIndex);
  });

  it("makes the date-tooltip spans keyboard-focusable (P11-R-21)", async () => {
    listSources.mockResolvedValue([
      { ...baseSource, last_attempt_at: "2026-01-01T00:00:00Z" },
    ]);
    const wrapper = await mountView();

    const activator = wrapper.find(".date-tooltip-activator");
    expect(activator.exists()).toBe(true);
    expect(activator.attributes("tabindex")).toBe("0");
  });

  it(
    "no longer wraps the table in a redundant scroll div (P11-R-10)",
    async () => {
      listSources.mockResolvedValue([baseSource]);
      const wrapper = await mountView();

      expect(wrapper.find(".sources-table-scroll").exists()).toBe(false);
    },
  );

  it("folds Type/Intake/Published ref into the Registration cell and " +
    "keeps Action reachable below the sm breakpoint (P11-R-11)", async () => {
    smAndDownRef.value = true;
    listSources.mockResolvedValue([
      {
        ...baseSource,
        type: "filesystem",
        intake: ["poll"],
        published_ref: "local",
      },
    ]);
    const wrapper = await mountView();

    const headers = wrapper.findAll("th[scope='col']").map((h) => h.text());
    expect(headers).not.toContain("Type");
    expect(headers).not.toContain("Intake");
    expect(headers).not.toContain("Published ref");
    expect(headers).toContain("Registration");
    expect(headers).toContain("Status");

    const registrationCell = wrapper.find("th[scope='row']");
    expect(registrationCell.text()).toContain("filesystem");
    expect(registrationCell.text()).toContain("poll");
    expect(registrationCell.text()).toContain("local");

    const pollNowButton = wrapper
      .findAll("button")
      .find((btn) => btn.text().includes("Poll now"));
    expect(pollNowButton).toBeDefined();
    expect(pollNowButton!.exists()).toBe(true);
  });

  it("shows the normal Type/Intake/Published ref columns at md " +
    "and up", async () => {
    smAndDownRef.value = false;
    listSources.mockResolvedValue([baseSource]);
    const wrapper = await mountView();

    const headers = wrapper.findAll("th[scope='col']").map((h) => h.text());
    expect(headers).toContain("Type");
    expect(headers).toContain("Intake");
    expect(headers).toContain("Published ref");
  });

  it("spans the problem sub-row across every visible column when " +
    "columns are folded (sm)", async () => {
    smAndDownRef.value = true;
    listSources.mockResolvedValue([
      {
        ...baseSource,
        last_status: "failed",
        stale: false,
        last_error: {
          problems: [{ code: "source_error", message: "fake source is down" }],
        },
      },
    ]);
    const wrapper = await mountView();

    const rows = wrapper.findAll("tbody > tr");
    expect(rows.length).toBe(2);
    const subRowCell = rows[1].find("td");
    // Registration, Status, Last attempt, Last success, Not indexed,
    // Action.
    expect(subRowCell.attributes("colspan")).toBe("6");
  });

  it("shows the not-indexed count per registration, linking to the list filtered by that source", async () => {
    listSources.mockResolvedValue([
      { ...baseSource, id: "central", not_indexed_count: 3 },
      { ...baseSource, id: "quiet", not_indexed_count: 0 },
    ]);
    const wrapper = await mountView();

    const link = wrapper.find("a[href='/not-indexed?source=central']");
    expect(link.exists()).toBe(true);
    expect(link.text()).toBe("3 not indexed");
    expect(wrapper.findAll("a[href^='/not-indexed']").length).toBe(1);
    expect(wrapper.text()).toContain("None");
  });

  describe("namespaces", () => {
    const payments: SourceOut = {
      ...baseSource,
      id: "ledger",
      namespace: "payments",
    };

    it("shows each registration's namespace by title in its own column", async () => {
      listSources.mockResolvedValue([baseSource, payments]);
      const wrapper = await mountView();

      const headers = wrapper.findAll("thead th").map((th) => th.text());
      expect(headers).toContain("Namespace");
      const rows = wrapper.findAll("tbody tr");
      expect(rows[0].text()).toContain("Platform engineering");
      expect(rows[1].text()).toContain("Payments");
    });

    it("folds the namespace into the registration cell on a narrow screen", async () => {
      smAndDownRef.value = true;
      listSources.mockResolvedValue([payments]);
      const wrapper = await mountView();

      expect(wrapper.findAll("thead th").map((th) => th.text())).not.toContain(
        "Namespace",
      );
      expect(wrapper.find("tbody th").text()).toContain("Payments");
    });

    it("offers Poll now only on rows of a namespace the caller operates", async () => {
      readOnlyNamespaces = ["payments"];
      listSources.mockResolvedValue([baseSource, payments]);
      const wrapper = await mountView();

      expect(wrapper.text()).toContain("Poll all");
      const rows = wrapper.findAll("tbody tr");
      expect(rows[0].text()).toContain("Poll now");
      expect(rows[1].text()).not.toContain("Poll now");
    });

    it("says the details are withheld for a failed row the caller does not operate", async () => {
      readOnlyNamespaces = ["payments"];
      listSources.mockResolvedValue([
        {
          ...payments,
          last_status: "failed",
          last_attempt_at: "2026-01-01T00:00:00Z",
          config_error: null,
          last_error: null,
        },
      ]);
      const wrapper = await mountView();

      expect(wrapper.text()).toContain("Failed");
      expect(wrapper.text()).toContain(
        "Problem details are shown to operators of this namespace.",
      );
      expect(wrapper.find("li").exists()).toBe(false);
    });

    it("adds no note for a healthy row the caller does not operate", async () => {
      readOnlyNamespaces = ["payments"];
      listSources.mockResolvedValue([
        { ...payments, last_status: "success", stale: false },
      ]);
      const wrapper = await mountView();

      expect(wrapper.text()).not.toContain("Problem details");
      expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    });

    it("still shows an operated row's problem next to a withheld one", async () => {
      readOnlyNamespaces = ["payments"];
      listSources.mockResolvedValue([
        {
          ...baseSource,
          last_status: "failed",
          last_error: { source_error: "connection refused" },
        },
        { ...payments, last_status: "failed" },
      ]);
      const wrapper = await mountView();

      expect(wrapper.text()).toContain("connection refused");
      expect(wrapper.text()).toContain("Problem details are shown to operators");
    });
  });
});
