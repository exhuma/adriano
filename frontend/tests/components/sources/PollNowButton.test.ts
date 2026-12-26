/**
 * Ensure Poll now shows the state of the open poll job on the button
 * itself, explains a wait, and takes no second request meanwhile.
 */
import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";

import { VTooltip } from "vuetify/components";

import PollNowButton from "@/components/sources/PollNowButton.vue";
import vuetify from "@/plugins/vuetify";
import type { PollJob } from "@/types/sources";

import { pollJob } from "../../support/pollJob";

function mountButton(job: PollJob | null) {
  return mount(PollNowButton, {
    props: { job, namespaceTitle: "Payments", disabled: false },
    global: { plugins: [vuetify] },
    attachTo: document.body,
  });
}

describe("PollNowButton", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it.each([
    [{ state: "pending", runner: "stopped" }, true, "Waits until a runner for Payments starts."],
    [{ state: "pending", runner: "ok" }, true, "Waits for the Payments runner."],
    [{ state: "running", runner: "ok" }, false, "The Payments runner is reading this source."],
  ] as [Partial<PollJob>, boolean, string][])(
    "explains an open job %o and refuses another request",
    async (state, queued, text) => {
      const wrapper = mountButton(pollJob(state));

      await wrapper.find("button").trigger("click");

      expect(wrapper.text().includes("Queued")).toBe(queued);
      expect(wrapper.findComponent(VTooltip).props("text")).toBe(text);
      expect(wrapper.find("button").attributes("aria-disabled")).toBe("true");
      expect(wrapper.emitted("poll")).toBeUndefined();
    },
  );

  it.each([
    ["without a job", null],
    ["after a finished job", pollJob({ state: "done" })],
    ["after a failed job", pollJob({ state: "failed" })],
  ])("requests a poll %s", async (_when, job) => {
    const wrapper = mountButton(job);

    await wrapper.find("button").trigger("click");

    expect(wrapper.emitted("poll")).toHaveLength(1);
  });
});
