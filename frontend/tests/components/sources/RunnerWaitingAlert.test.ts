/**
 * Ensure the "no runner" warning appears only for a pending job whose
 * runner is not ok.
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import RunnerWaitingAlert from "@/components/sources/RunnerWaitingAlert.vue";
import vuetify from "@/plugins/vuetify";
import type { NamespaceRunner, PollJob, RunnerState } from "@/types/sources";

import { namespaceRunner, pollJob } from "../../support/pollJob";

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    namespaceTitle: (namespace: string) =>
      ({ payments: "Payments" })[namespace] ?? namespace,
  }),
}));

function job(state: PollJob["state"]): PollJob {
  return pollJob({
    namespace: "payments",
    state,
    requested_by_display: null,
    runner: "none",
  });
}

function mountAlert(runners: NamespaceRunner[]) {
  return mount(RunnerWaitingAlert, {
    props: { runners },
    global: { plugins: [vuetify] },
  });
}

describe("RunnerWaitingAlert", () => {
  it("warns about a pending job while no runner is checked in", () => {
    const wrapper = mountAlert([namespaceRunner("none", [job("pending")])]);

    expect(wrapper.text()).toContain(
      "No runner for Payments is checked in; the poll waits until one starts.",
    );
  });

  it.each(["stale", "stopped"] as RunnerState[])(
    "warns about a pending job for a %s runner",
    (state) => {
      const wrapper = mountAlert([namespaceRunner(state, [job("pending")])]);

      expect(wrapper.text()).toContain("the poll waits until one starts");
    },
  );

  it("does not warn when the runner is ok", () => {
    const wrapper = mountAlert([namespaceRunner("ok", [job("pending")])]);

    expect(wrapper.text()).not.toContain("the poll waits");
  });

  it.each(["running", "done", "failed"] as PollJob["state"][])(
    "does not warn for a %s job without a runner",
    (state) => {
      const wrapper = mountAlert([namespaceRunner("none", [job(state)])]);

      expect(wrapper.text()).not.toContain("the poll waits");
    },
  );

  it("does not warn without any job", () => {
    const wrapper = mountAlert([namespaceRunner("none")]);

    expect(wrapper.text()).not.toContain("the poll waits");
  });
});
