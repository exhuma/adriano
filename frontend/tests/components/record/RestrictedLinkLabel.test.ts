/**
 * Ensure the placeholder for a link into an unreadable space names
 * the space when the backend sends its id, and says only "another
 * space" when it withholds it (`null`).
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import RestrictedLinkLabel from "@/components/record/RestrictedLinkLabel.vue";
import vuetify from "@/plugins/vuetify";

function label(space: string | null) {
  return mount(RestrictedLinkLabel, {
    props: { space },
    global: { plugins: [vuetify] },
  });
}

describe("RestrictedLinkLabel", () => {
  it("names the space when the backend sends it", () => {
    const wrapper = label("payments");

    expect(wrapper.text()).toBe("ADR in space payments (no access)");
    expect(wrapper.find("code").text()).toBe("payments");
  });

  it("says 'another space' when the id is withheld", () => {
    const wrapper = label(null);

    expect(wrapper.text()).toBe("ADR in another space (no access)");
    expect(wrapper.find("code").exists()).toBe(false);
  });
});
