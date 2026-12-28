/** Shared helpers: mount the Sources page on a memory router. */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";

import vuetify from "@/plugins/vuetify";
import type { SourceOut } from "@/types/sources";
import SourcesView from "@/views/SourcesView.vue";

/** A source in the `platform` space that was never read. */
export const baseSource: SourceOut = {
  id: "5e5e5e5e-0000-4000-8000-000000000001",
  space: "platform",
  name: "central",
  adapter: "gitlab",
  activity: "idle",
  waiting_for_runner: false,
  last_attempt_at: null,
  last_success_at: null,
  last_status: "never",
  problems: [],
  stale: true,
  not_indexed_count: 0,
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
      { path: "/spaces/:any(.*)", component: { template: "<div />" } },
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
