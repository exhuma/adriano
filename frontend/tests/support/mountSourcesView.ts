/** Shared helpers: mount the Sources page on a memory router. */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";

import vuetify from "@/plugins/vuetify";
import type { SourceOut } from "@/types/sources";
import SourcesView from "@/views/SourcesView.vue";

/** A healthy, pollable registration in the `platform` namespace. */
export const baseSource: SourceOut = {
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

/**
 * Mount `SourcesView`, once its first load has settled.
 *
 * :returns: The mounted wrapper.
 */
export async function mountView() {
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

/** Click the first button whose text contains `label`, then settle. */
export async function clickButton(
  wrapper: Awaited<ReturnType<typeof mountView>>,
  label: string,
) {
  await wrapper
    .findAll("button")
    .find((btn) => btn.text().includes(label))!
    .trigger("click");
  await flushPromises();
}
