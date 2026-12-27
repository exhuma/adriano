import { createMemoryHistory, createRouter, type Router } from "vue-router";

/**
 * A router with the record routes mapped to empty components, for
 * component tests that only need `<router-link>` to resolve.
 */
export function stubRecordRouter(): Router {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/spaces/:ns/records/:uuid", component: { template: "<div />" } },
      {
        path: "/spaces/:ns/records/:uuid/candidates/:ref(.*)",
        component: { template: "<div />" },
      },
    ],
  });
}
