/** Application routes. Search terms and filters live in the query
 * string (`q`, `source`, `project`, `state`, `needs_approval`, and the
 * repeatable `space`), so
 * the landing page is shareable by URL alone. */
import { createRouter, createWebHistory } from "vue-router";

import { keepInvitation } from "@/composables/useInvitation";

declare module "vue-router" {
  interface RouteMeta {
    /** The page shows internal state (source configuration, files
     *  that could not be indexed) that is never public: a signed-out
     *  visitor gets a sign-in prompt instead of the page. */
    requiresSession?: boolean;
    /** What the sign-in prompt of such a page says instead of the
     *  usual text. */
    signInPrompt?: { heading: string; text: string };
  }
}

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: "/",
      name: "search",
      component: () => import("@/views/SearchView.vue"),
    },
    {
      path: "/spaces/:ns/records/:uuid",
      name: "record",
      component: () => import("@/views/RecordView.vue"),
      props: (route) => ({
        space: route.params.ns,
        uuid: route.params.uuid,
      }),
    },
    {
      // The ref is a git ref and may contain slashes, so it takes the
      // rest of the path. `ref` is a reserved attribute name in Vue,
      // so the view receives it as `candidateRef`.
      path: "/spaces/:ns/records/:uuid/candidates/:ref(.*)",
      name: "record-candidate",
      component: () => import("@/views/RecordView.vue"),
      props: (route) => ({
        space: route.params.ns,
        uuid: route.params.uuid,
        candidateRef: route.params.ref,
      }),
    },
    {
      path: "/spaces",
      name: "spaces",
      component: () => import("@/views/SpacesView.vue"),
    },
    {
      path: "/spaces/:slug",
      name: "space",
      component: () => import("@/views/SpaceView.vue"),
      props: true,
    },
    {
      path: "/spaces/:slug/:section(people|sources|runners)",
      name: "space-section",
      component: () => import("@/views/SpaceView.vue"),
      props: true,
      meta: { requiresSession: true },
    },
    {
      path: "/spaces/:slug/sources/:sourceId/push-tokens",
      name: "push-tokens",
      component: () => import("@/views/PushTokensView.vue"),
      props: true,
      meta: { requiresSession: true },
    },
    {
      path: "/invitation",
      name: "invitation",
      component: () => import("@/views/InvitationView.vue"),
      meta: {
        requiresSession: true,
        signInPrompt: {
          heading: "You have an invitation",
          text:
            "Sign in to see which space it is for. You can still " +
            "decline it then.",
        },
      },
    },
    {
      path: "/admin",
      name: "admin",
      component: () => import("@/views/AdminView.vue"),
      meta: { requiresSession: true },
    },
    {
      path: "/sources",
      name: "sources",
      component: () => import("@/views/SourcesView.vue"),
      meta: { requiresSession: true },
    },
    {
      path: "/not-indexed",
      name: "not-indexed",
      component: () => import("@/views/NotIndexedView.vue"),
      meta: { requiresSession: true },
    },
    {
      // The location is four query parameters (see
      // `utils/notIndexedPaths.ts`).
      path: "/not-indexed/entry",
      name: "not-indexed-entry",
      component: () => import("@/views/NotIndexedEntryView.vue"),
      meta: { requiresSession: true },
    },
    {
      path: "/:pathMatch(.*)*",
      name: "not-found",
      component: () => import("@/views/NotFoundView.vue"),
    },
  ],
});

// The token of an invitation leaves the address before anything else
// happens: it must not stay in the history, and the address without it
// is where the sign-in returns to.
router.beforeEach((to) => {
  if (to.name === "invitation" && to.hash) {
    keepInvitation(to.hash.slice(1));
    return { name: "invitation", replace: true };
  }
});

export default router;
