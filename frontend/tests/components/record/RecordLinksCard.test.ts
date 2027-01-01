/**
 * Ensure outbound/inbound links never show a full raw UUID as
 * primary content: a resolved link uses its title; an unresolved or
 * untitled target shows a short UUID with the full value reachable
 * via tooltip and copy-to-clipboard.
 */
import { mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import vuetify from "@/plugins/vuetify";
import RecordLinksCard from "@/components/record/RecordLinksCard.vue";
import type { InboundLinkOut, OutboundLinkOut } from "@/types/records";

const TARGET_UUID = "33333333-3333-3333-3333-333333333333";

/** A real router (not a stub) so `<router-link>` resolves to a real,
 *  inspectable `<a>` -- needed by the "New issues" #1/#2 tests below,
 *  which check the link's own classes. */
const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: "/", component: { template: "<div />" } },
    { path: "/spaces/:ns/records/:uuid", component: { template: "<div />" } },
  ],
});

function mountCard(
  outboundLinks: OutboundLinkOut[],
  inboundLinks: InboundLinkOut[] = [],
  draft = false,
) {
  return mount(RecordLinksCard, {
    props: { space: "platform", outboundLinks, inboundLinks, draft },
    global: { plugins: [router, vuetify] },
  });
}

describe("RecordLinksCard", () => {
  beforeEach(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      configurable: true,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows the target's title as the link text when resolved", () => {
    const wrapper = mountCard([
      {
        link_type: "updates",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: true,
        target_title: "Adopt gRPC for internal APIs",
      },
    ]);

    expect(wrapper.text()).toContain("Adopt gRPC for internal APIs");
    expect(wrapper.text()).not.toContain(TARGET_UUID);
  });

  it("links a resolved outbound link to the target's ADR page by UUID", () => {
    const wrapper = mountCard([
      {
        link_type: "updates",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: true,
        target_title: "Adopt gRPC for internal APIs",
      },
    ]);

    expect(wrapper.find(`a[href='/spaces/platform/records/${TARGET_UUID}']`).exists()).toBe(true);
  });

  it("shows no link for an unresolved target", () => {
    const wrapper = mountCard([
      {
        link_type: "updates",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: false,
        target_title: null,
      },
    ]);

    expect(wrapper.find("a").exists()).toBe(false);
  });

  it("links an inbound link to the source's ADR page by UUID", () => {
    const sourceId = "55555555-5555-5555-5555-555555555555";
    const wrapper = mountCard(
      [],
      [{ link_type: "updated_by", source_space: "platform", restricted: false, source_uuid: sourceId, source_title: "v2", draft: false }],
    );

    expect(wrapper.find(`a[href='/spaces/platform/records/${sourceId}']`).exists()).toBe(true);
  });

  it("shows a short UUID with copy for a resolved-but-untitled target", () => {
    const wrapper = mountCard([
      {
        link_type: "updates",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: true,
        target_title: null,
      },
    ]);

    expect(wrapper.text()).toContain("Untitled");
    expect(wrapper.text()).not.toContain(TARGET_UUID);
    const code = wrapper.find("code");
    expect(code.text()).toBe("33333333");
    expect(code.attributes("title")).toBe(TARGET_UUID);
    expect(wrapper.find("button").exists()).toBe(true);
  });

  it("shows a short UUID with copy for a missing target", () => {
    const wrapper = mountCard([
      {
        link_type: "obsoletes",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: false,
        target_title: null,
      },
    ]);

    expect(wrapper.text()).toContain("Missing target");
    expect(wrapper.text()).not.toContain(TARGET_UUID);
    const code = wrapper.find("code");
    expect(code.text()).toBe("33333333");
    expect(code.attributes("title")).toBe(TARGET_UUID);
  });

  it("copies the full target UUID, not the shortened form", async () => {
    const wrapper = mountCard([
      {
        link_type: "obsoletes",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: false,
        target_title: null,
      },
    ]);

    await wrapper.find("button").trigger("click");

    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(TARGET_UUID);
  });

  it("never shows a raw UUID for an inbound link (it has a title)", () => {
    const sourceId = "55555555-5555-5555-5555-555555555555";
    const wrapper = mountCard(
      [],
      [
        {
          link_type: "updated_by",
          source_space: "platform",
          restricted: false,
          source_uuid: sourceId,
          source_title: "Use PostgreSQL v2",
          draft: false,
        },
      ],
    );

    expect(wrapper.text()).toContain("Use PostgreSQL v2");
    expect(wrapper.text()).not.toContain(sourceId);
  });

  // a resolved outbound link's own box
  // must be >=24px tall (`d-inline-block py-1`) and theme-coloured
  // (`text-primary`), with its `v-list-item-subtitle` ancestor's
  // medium-emphasis opacity reset to 1 so that colour is not
  // refaded under 4.5:1.
  it("enlarges and colours a resolved outbound link", () => {
    const wrapper = mountCard([
      {
        link_type: "updates",
        target_space: "platform",
        restricted: false,
        target_uuid: TARGET_UUID,
        resolved: true,
        target_title: "Adopt gRPC for internal APIs",
      },
    ]);

    const link = wrapper.findComponent({ name: "RouterLink" });
    expect(link.classes()).toContain("text-primary");
    expect(link.classes()).toContain("d-inline-block");
    expect(link.classes()).toContain("py-1");
    const subtitle = wrapper.find(".v-list-item-subtitle");
    expect(subtitle.attributes("style")).toContain(
      "--v-list-item-subtitle-opacity: 1",
    );
  });

  // Same follow-up: inbound links are always resolved, so the
  // opacity override and the colour/target-size classes apply
  // unconditionally.
  it("enlarges and colours an inbound link", () => {
    const sourceId = "55555555-5555-5555-5555-555555555555";
    const wrapper = mountCard(
      [],
      [
        {
          link_type: "updated_by",
          source_space: "platform",
          restricted: false,
          source_uuid: sourceId,
          source_title: "Use PostgreSQL v2",
          draft: false,
        },
      ],
    );

    const link = wrapper.findComponent({ name: "RouterLink" });
    expect(link.classes()).toContain("text-primary");
    expect(link.classes()).toContain("d-inline-block");
    expect(link.classes()).toContain("py-1");
    const subtitle = wrapper.find(".v-list-item-subtitle");
    expect(subtitle.attributes("style")).toContain(
      "--v-list-item-subtitle-opacity: 1",
    );
  });

  it("marks only a draft's inbound link as having no effect yet", () => {
    const wrapper = mountCard(
      [],
      [
        {
          link_type: "obsoleted_by",
          source_space: "platform",
          restricted: false,
          source_uuid: "55555555-5555-5555-5555-555555555555",
          source_title: "Use PostgreSQL v2",
          draft: true,
        },
        {
          link_type: "updated_by",
          source_space: "platform",
          restricted: false,
          source_uuid: "66666666-6666-6666-6666-666666666666",
          source_title: "Use PostgreSQL v3",
          draft: false,
        },
      ],
    );

    const rows = wrapper.findAll(".v-list-item");
    expect(rows[0].text()).toContain("Draft — no effect yet");
    expect(rows[1].text()).not.toContain("Draft");
  });

  it("marks the outbound links of a draft as having no effect yet", () => {
    const link: OutboundLinkOut = {
      link_type: "obsoletes",
      target_space: "platform",
      restricted: false,
      target_uuid: TARGET_UUID,
      resolved: true,
      target_title: "Adopt gRPC for internal APIs",
    };

    expect(mountCard([link], [], true).text()).toContain("Draft — no effect yet");
    expect(mountCard([link]).text()).not.toContain("Draft");
  });

  describe("spaces", () => {
    const PAYMENTS_UUID = "66666666-6666-6666-6666-666666666666";

    it("links a readable target in another space and names that space", () => {
      const wrapper = mountCard([
        {
          link_type: "updates",
          target_space: "payments",
          restricted: false,
          target_uuid: PAYMENTS_UUID,
          resolved: true,
          target_title: "Ledger format",
        },
      ]);

      const link = wrapper.find(`a[href='/spaces/payments/records/${PAYMENTS_UUID}']`);
      expect(link.exists()).toBe(true);
      expect(link.text()).toBe("Ledger format");
      expect(wrapper.text()).toContain("in payments");
      expect(wrapper.text()).toContain("Other space — status unchanged");
    });

    it("says that an inbound link from another space has no effect", () => {
      const wrapper = mountCard(
        [],
        [
          {
            link_type: "obsoleted_by",
            source_space: "payments",
            restricted: false,
            source_uuid: PAYMENTS_UUID,
            source_title: "Ledger format",
            draft: false,
          },
        ],
      );

      expect(wrapper.text()).toContain("Other space — status unchanged");
    });

    it("does not name the space of a link within the same space", () => {
      const wrapper = mountCard([
        {
          link_type: "updates",
          target_space: "platform",
          restricted: false,
          target_uuid: TARGET_UUID,
          resolved: true,
          target_title: "Adopt gRPC",
        },
      ]);

      expect(wrapper.text()).not.toContain("in platform");
      expect(wrapper.text()).not.toContain("Other space");
    });

    it("shows a restricted outbound link as a lock placeholder, never a link", () => {
      const wrapper = mountCard([
        {
          link_type: "obsoletes",
          target_space: "payments",
          restricted: true,
          target_uuid: PAYMENTS_UUID,
          resolved: false,
          target_title: null,
        },
      ]);

      expect(wrapper.find("a").exists()).toBe(false);
      expect(wrapper.find(".mdi-lock-outline").exists()).toBe(true);
      expect(wrapper.text()).toContain("ADR in space payments (no access)");
      expect(wrapper.text()).not.toContain("Missing target");
      expect(wrapper.text()).not.toContain(PAYMENTS_UUID.slice(0, 8));
      expect(wrapper.find("button").exists()).toBe(false);
    });

    it("shows a restricted inbound link with its type, no title and no link", () => {
      const wrapper = mountCard(
        [],
        [
          {
            link_type: "obsoleted_by",
            source_space: "payments",
            restricted: true,
            source_uuid: null,
            source_title: null,
            draft: false,
          },
        ],
      );

      expect(wrapper.find("a").exists()).toBe(false);
      expect(wrapper.text()).toContain("Obsoleted by");
      expect(wrapper.text()).toContain("ADR in space payments (no access)");
    });

    it("never shows a draft chip on a restricted placeholder", () => {
      const wrapper = mountCard(
        [],
        [
          {
            link_type: "obsoleted_by",
            source_space: "payments",
            restricted: true,
            source_uuid: null,
            source_title: null,
            draft: true,
          },
        ],
      );

      expect(wrapper.text()).toContain("ADR in space payments (no access)");
      expect(wrapper.text()).not.toContain("Draft");
    });

    it("keeps today's missing-target rendering for an unresolved, unrestricted link", () => {
      const wrapper = mountCard([
        {
          link_type: "updates",
          target_space: "platform",
          restricted: false,
          target_uuid: TARGET_UUID,
          resolved: false,
          target_title: null,
        },
      ]);

      expect(wrapper.text()).toContain("Missing target");
      expect(wrapper.find(".mdi-lock-outline").exists()).toBe(false);
    });

    it("links a readable inbound link in another space and names it", () => {
      const wrapper = mountCard(
        [],
        [
          {
            link_type: "updated_by",
            source_space: "payments",
            restricted: false,
            source_uuid: PAYMENTS_UUID,
            source_title: "Ledger v2",
            draft: false,
          },
        ],
      );

      expect(
        wrapper.find(`a[href='/spaces/payments/records/${PAYMENTS_UUID}']`).exists(),
      ).toBe(true);
      expect(wrapper.text()).toContain("in payments");
    });
  });
});
