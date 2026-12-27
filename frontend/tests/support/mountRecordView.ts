/** Shared helper: mount the record page on a memory router. */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter, type Router } from "vue-router";

import vuetify from "@/plugins/vuetify";
import RecordView from "@/views/RecordView.vue";

/**
 * A memory router on the platform record's page.
 *
 * :returns: The router, ready.
 */
export async function makeRouter(): Promise<Router> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      {
        path: "/spaces/:ns/records/:uuid",
        name: "record",
        component: RecordView,
        props: true,
      },
    ],
  });
  await router.push("/spaces/platform/records/11111111-1111-1111-1111-111111111111");
  await router.isReady();
  return router;
}

/**
 * Mount `RecordView` for the platform record, once its first load
 * has settled.
 *
 * :returns: The mounted wrapper.
 */
export async function mountRecordView() {
  const router = await makeRouter();
  const wrapper = mount(RecordView, {
    props: { space: "platform", uuid: "22222222-2222-2222-2222-222222222222" },
    global: { plugins: [router, vuetify] },
  });
  await flushPromises();
  return wrapper;
}
