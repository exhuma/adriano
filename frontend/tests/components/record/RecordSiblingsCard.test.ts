/**
 * Ensure the "Other revisions" card shows each sibling's own approval
 * chip, and the neutral "Blocked" status (not "Pending approval")
 * for a sibling whose content cannot be decided (R-02).
 */
import { mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter, type Router } from "vue-router";
import { describe, expect, it } from "vitest";

import vuetify from "@/plugins/vuetify";
import RecordSiblingsCard from "@/components/record/RecordSiblingsCard.vue";
import type { SiblingOut } from "@/types/records";

function sibling(overrides: Partial<SiblingOut> = {}): SiblingOut {
  return {
    namespace: "platform",
    adr_uuid: "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
    kind: "candidate",
    source_id: "central",
    project: "platform",
    path: "doc/decisions/2024-12-24-use-postgres.md",
    ref: "feature/x",
    digest: "sha256-v1:abc",
    title: "Use PostgreSQL",
    decision_date: "2024-12-24",
    decision_date_inferred: false,
    approval_state: "pending",
    approvable: true,
    ...overrides,
  };
}

async function mountCard(siblings: SiblingOut[]) {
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
  return mount(RecordSiblingsCard, {
    props: { siblings },
    global: { plugins: [router, vuetify] },
  });
}

describe("RecordSiblingsCard", () => {
  it("shows an approvable sibling's own approval state", async () => {
    const wrapper = await mountCard([sibling()]);

    expect(wrapper.text()).toContain("Pending approval");
    expect(wrapper.text()).not.toContain("Blocked");
  });

  it("shows 'Blocked' for a sibling that cannot be decided", async () => {
    const wrapper = await mountCard([sibling({ approvable: false })]);

    expect(wrapper.text()).toContain("Blocked");
    expect(wrapper.text()).not.toContain("Pending approval");
  });

  // the link's own box must be >=24px
  // tall (`d-inline-block py-1`, since it was only as tall as its
  // text line), and theme-coloured instead of the browser default
  // (`text-primary`).
  it("gives the link a theme colour and an enlarged target box", async () => {
    const wrapper = await mountCard([sibling()]);
    const link = wrapper.findComponent({ name: "RouterLink" });

    expect(link.classes()).toContain("text-primary");
    expect(link.classes()).toContain("d-inline-block");
    expect(link.classes()).toContain("py-1");
  });

  it("links a candidate to its own page, keeping a slashed ref intact", async () => {
    const wrapper = await mountCard([sibling({ kind: "candidate", ref: "feature/x" })]);

    expect(
      wrapper
        .find("a[href='/ns/platform/records/eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee/candidates/feature/x']")
        .exists(),
    ).toBe(true);
  });

  it("links the published row to the ADR page", async () => {
    const wrapper = await mountCard([sibling({ kind: "published", ref: "main" })]);

    expect(
      wrapper.find("a[href='/ns/platform/records/eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee']").exists(),
    ).toBe(true);
  });
});
