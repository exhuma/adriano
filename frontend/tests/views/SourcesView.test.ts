/**
 * Ensure "Poll all"/"Poll now" render only for callers with the
 * `operate` permission, list errors are shown with actionable text,
 * and the table shows one status chip per row, the problem/recovery
 * sub-row, accessible absolute dates and the operator hint below the
 * table. Also covers the columns folding below the `sm` breakpoint
 * (P11-R-11/R-21). Poll jobs and runners are in
 * `SourcesView.polling.test.ts`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import StatusChip from "@/components/StatusChip.vue";
import type { SourceOut } from "@/types/sources";

import { baseSource, mountView } from "../support/mountSourcesView";
import {
  listSources,
  resetSourcesMocks,
  smAndDownRef,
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

describe("SourcesView", () => {
  beforeEach(() => {
    resetSourcesMocks();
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
    viewState.canOperate = false;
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
      viewState.readOnlyNamespaces = ["platform"];
      listSources.mockResolvedValue([baseSource, manual]);
      const wrapper = await mountView();

      const cells = wrapper.findAll("tbody tr").map((tr) => tr.findAll("td").at(-1)!.text());
      expect(cells).toEqual(["—", "—"]);
    });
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
    viewState.canOperate = false;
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
    viewState.canOperate = false;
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
    viewState.canOperate = false;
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
      viewState.readOnlyNamespaces = ["payments"];
      listSources.mockResolvedValue([baseSource, payments]);
      const wrapper = await mountView();

      expect(wrapper.text()).toContain("Poll all");
      const rows = wrapper.findAll("tbody tr");
      expect(rows[0].text()).toContain("Poll now");
      expect(rows[1].text()).not.toContain("Poll now");
    });

    it("says the details are withheld for a failed row the caller does not operate", async () => {
      viewState.readOnlyNamespaces = ["payments"];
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
      viewState.readOnlyNamespaces = ["payments"];
      listSources.mockResolvedValue([
        { ...payments, last_status: "success", stale: false },
      ]);
      const wrapper = await mountView();

      expect(wrapper.text()).not.toContain("Problem details");
      expect(wrapper.findAll("tbody tr")).toHaveLength(1);
    });

    it("still shows an operated row's problem next to a withheld one", async () => {
      viewState.readOnlyNamespaces = ["payments"];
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
