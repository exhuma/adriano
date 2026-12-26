/**
 * Ensure the runner chips show each state for the namespaces that
 * need a runner.
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

import RunnerStatus from "@/components/sources/RunnerStatus.vue";
import vuetify from "@/plugins/vuetify";
import type { NamespaceRunner, RunnerState } from "@/types/sources";

import { namespaceRunner } from "../../support/pollJob";

vi.mock("@/composables/useAuth", () => ({
  useAuth: () => ({
    namespaceTitle: (namespace: string) =>
      ({ payments: "Payments" })[namespace] ?? namespace,
  }),
}));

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
});
