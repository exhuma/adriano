/**
 * Ensure the runner chips show each state for the namespaces that
 * need a runner, and that the "no runner" warning appears only for a
 * pending job whose runner is not ok.
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import RunnerStatus from "@/components/sources/RunnerStatus.vue";
import vuetify from "@/plugins/vuetify";
import type { NamespaceRunner, PollJob, RunnerState } from "@/types/sources";

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    namespaceTitle: (namespace: string) =>
      ({ payments: "Payments" })[namespace] ?? namespace,
  }),
}));

function job(state: PollJob["state"]): PollJob {
  return {
    id: "job-1",
    namespace: "payments",
    source_id: null,
    trigger: "api",
    state,
    requested_at: "2026-01-01T00:00:00Z",
    started_at: null,
    finished_at: null,
    requested_by_display: null,
    outcome: [],
    error: null,
    runner: "none",
  };
}

function entry(
  state: RunnerState,
  jobs: PollJob[] = [],
  overrides: Partial<NamespaceRunner> = {},
): NamespaceRunner {
  return {
    namespace: "payments",
    expected: true,
    state,
    runner:
      state === "none"
        ? null
        : {
            started_at: "2026-01-01T00:00:00Z",
            heartbeat_at: "2026-01-01T00:10:00Z",
            stopped_at: state === "stopped" ? "2026-01-01T00:11:00Z" : null,
            poll_interval_minutes: 15,
            next_poll_at: "2026-01-01T00:25:00Z",
            activity: "idle",
          },
    jobs,
    ...overrides,
  };
}

function mountStatus(runners: NamespaceRunner[]) {
  return mount(RunnerStatus, {
    props: { runners },
    global: { plugins: [vuetify] },
  });
}

describe("RunnerStatus", () => {
  it.each([
    ["ok", "Payments: Runner OK"],
    ["stale", "Payments: Runner not responding"],
    ["none", "Payments: No runner"],
    ["stopped", "Payments: Runner stopped"],
  ] as [RunnerState, string][])("shows a chip for a %s runner", (state, text) => {
    const wrapper = mountStatus([entry(state)]);

    expect(wrapper.find('[data-testid="runner-payments"]').text()).toContain(text);
  });

  it("shows nothing for a namespace that needs no runner", () => {
    const wrapper = mountStatus([entry("none", [], { expected: false })]);

    expect(wrapper.text()).toBe("");
  });

  it("warns about a pending job while no runner is checked in", () => {
    const wrapper = mountStatus([entry("none", [job("pending")])]);

    expect(wrapper.text()).toContain(
      "No runner for Payments is checked in; the poll waits until one starts.",
    );
  });

  it.each(["stale", "stopped"] as RunnerState[])(
    "warns about a pending job for a %s runner",
    (state) => {
      const wrapper = mountStatus([entry(state, [job("pending")])]);

      expect(wrapper.text()).toContain("the poll waits until one starts");
    },
  );

  it("does not warn when the runner is ok", () => {
    const wrapper = mountStatus([entry("ok", [job("pending")])]);

    expect(wrapper.text()).not.toContain("the poll waits");
  });

  it.each(["running", "done", "failed"] as PollJob["state"][])(
    "does not warn for a %s job without a runner",
    (state) => {
      const wrapper = mountStatus([entry("none", [job(state)])]);

      expect(wrapper.text()).not.toContain("the poll waits");
    },
  );

  it("does not warn without any job", () => {
    const wrapper = mountStatus([entry("none")]);

    expect(wrapper.text()).not.toContain("the poll waits");
  });
});
