/**
 * Ensure the placeholder for a link into an unreadable namespace names
 * the namespace when the backend sends its id, and says only "another
 * namespace" when it withholds it (`null`).
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import RestrictedLinkLabel from "@/components/record/RestrictedLinkLabel.vue";
import vuetify from "@/plugins/vuetify";

function label(namespace: string | null) {
  return mount(RestrictedLinkLabel, {
    props: { namespace },
    global: { plugins: [vuetify] },
  });
}

describe("RestrictedLinkLabel", () => {
  it("names the namespace when the backend sends it", () => {
    const wrapper = label("payments");

    expect(wrapper.text()).toBe("ADR in namespace payments (no access)");
    expect(wrapper.find("code").text()).toBe("payments");
  });

  it("says 'another namespace' when the id is withheld", () => {
    const wrapper = label(null);

    expect(wrapper.text()).toBe("ADR in another namespace (no access)");
    expect(wrapper.find("code").exists()).toBe(false);
  });
});
