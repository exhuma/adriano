/**
 * Ensure `DivergenceBanner` uses neutral wording that works for both
 * a decision and an erratum, and picks the right competing-candidate
 * chip vocabulary for each.
 */
import { createMemoryHistory, createRouter, type Router } from "vue-router";
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import vuetify from "@/plugins/vuetify";
import DivergenceBanner from "@/components/DivergenceBanner.vue";
import type { CompetingCandidateOut } from "@/types/approval";

function candidate(
  overrides: Partial<CompetingCandidateOut> = {},
): CompetingCandidateOut {
  return {
    namespace: "platform",
    adr_uuid: "11111111-1111-1111-1111-111111111111",
    ref: "feature-x",
    path: "doc/decisions/2025-05-01-fix.md",
    digest: "sha256-v1:abc",
    approval_state: "pending",
    approvable: true,
    ...overrides,
  };
}

async function mountBanner(
  recordKind: "decision" | "erratum",
  overrides: Partial<CompetingCandidateOut> = {},
) {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/ns/:ns/records/:uuid", component: { template: "<div />" } },
      {
        path: "/ns/:ns/records/:uuid/candidates/:ref(.*)",
        component: { template: "<div />" },
      },
    ],
  });
  await router.push("/");
  const wrapper = mount(DivergenceBanner, {
    props: {
      divergence: null,
      competingCandidates: [candidate(overrides)],
      recordKind,
    },
    global: { plugins: [router, vuetify] },
  });
  return wrapper;
}

describe("DivergenceBanner", () => {
  it("never calls the competing identity 'this same decision' (neutral wording works for errata too)", async () => {
    const wrapper = await mountBanner("erratum");

    expect(wrapper.text()).not.toContain("this same decision");
    expect(wrapper.text()).toContain("this same record");
  });

  it("uses the erratum chip vocabulary for a competing candidate on an erratum page", async () => {
    const wrapper = await mountBanner("erratum");

    expect(wrapper.text()).toContain("Reported — Proposed (ref feature-x)");
  });

  it("uses the plain decision chip vocabulary for a competing candidate on a decision page", async () => {
    const wrapper = await mountBanner("decision");

    expect(wrapper.text()).toContain("Pending approval");
    expect(wrapper.text()).not.toContain("Reported");
  });

  it.each(["decision", "erratum"] as const)(
    "shows the neutral 'Blocked' for an unapprovable competing " +
      "candidate on a %s page (R-02)",
    async (recordKind) => {
      const wrapper = await mountBanner(recordKind, { approvable: false });

      expect(wrapper.text()).toContain("Blocked");
      expect(wrapper.text()).not.toContain("Pending approval");
      expect(wrapper.text()).not.toContain("Reported");
    },
  );

  it("links each other row of the ADR to its candidate page by UUID and ref", async () => {
    const router: Router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: "/", component: { template: "<div />" } },
        {
          path: "/ns/:ns/records/:uuid/candidates/:ref(.*)",
          component: { template: "<div />" },
        },
      ],
    });
    await router.push("/");
    const wrapper = mount(DivergenceBanner, {
      props: {
        divergence: {
          kind: "published_differs",
          other_digest: "sha256-v1:abc",
          other_rows: [
            {
              namespace: "platform",
              adr_uuid: "11111111-1111-1111-1111-111111111111",
              ref: "feature/x",
            },
          ],
          other_accepted: false,
          message: "The published row differs.",
        },
        competingCandidates: [candidate({ ref: "feature/y" })],
        recordKind: "decision",
      },
      global: { plugins: [router, vuetify] },
    });

    expect(
      wrapper
        .find("a[href='/ns/platform/records/11111111-1111-1111-1111-111111111111/candidates/feature/x']")
        .exists(),
    ).toBe(true);
    expect(
      wrapper
        .find("a[href='/ns/platform/records/11111111-1111-1111-1111-111111111111/candidates/feature/y']")
        .exists(),
    ).toBe(true);
  });
});
