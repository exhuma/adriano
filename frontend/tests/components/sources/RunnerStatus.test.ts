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
    const wrapper = mountStatus([namespaceRunner(state)]);

    expect(wrapper.find('[data-testid="runner-payments"]').text()).toContain(text);
  });

  it("makes the chip wrapper a keyboard-focusable tooltip activator", () => {
    const wrapper = mountStatus([namespaceRunner("ok")]);

    const activator = wrapper.find('[data-testid="runner-payments"]');
    expect(activator.attributes("tabindex")).toBe("0");
    expect(activator.classes()).toContain("tooltip-activator");
  });

  it("shows nothing for a namespace that needs no runner", () => {
    const wrapper = mountStatus([namespaceRunner("none", [], { expected: false })]);

    expect(wrapper.text()).toBe("");
  });

  it("warns about a pending job while no runner is checked in", () => {
    const wrapper = mountStatus([namespaceRunner("none", [job("pending")])]);

    expect(wrapper.text()).toContain(
      "No runner for Payments is checked in; the poll waits until one starts.",
    );
  });

  it.each(["stale", "stopped"] as RunnerState[])(
    "warns about a pending job for a %s runner",
    (state) => {
      const wrapper = mountStatus([namespaceRunner(state, [job("pending")])]);

      expect(wrapper.text()).toContain("the poll waits until one starts");
    },
  );

  it("does not warn when the runner is ok", () => {
    const wrapper = mountStatus([namespaceRunner("ok", [job("pending")])]);

    expect(wrapper.text()).not.toContain("the poll waits");
  });

  it.each(["running", "done", "failed"] as PollJob["state"][])(
    "does not warn for a %s job without a runner",
    (state) => {
      const wrapper = mountStatus([namespaceRunner("none", [job(state)])]);

      expect(wrapper.text()).not.toContain("the poll waits");
    },
  );

  it("does not warn without any job", () => {
    const wrapper = mountStatus([namespaceRunner("none")]);

    expect(wrapper.text()).not.toContain("the poll waits");
  });
});
