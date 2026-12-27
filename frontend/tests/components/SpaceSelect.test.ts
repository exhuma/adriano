/**
 * Ensure the space select appears only when there is more than one
 * space to choose from, and offers titles while the model holds ids.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import SpaceSelect from "@/components/SpaceSelect.vue";
import vuetify from "@/plugins/vuetify";

const TWO = [
  { title: "Platform engineering (3)", value: "platform" },
  { title: "Payments (1)", value: "payments" },
];

function mountSelect(options = TWO, modelValue: string[] = []) {
  return mount(SpaceSelect, {
    props: { modelValue, options },
    global: { plugins: [vuetify] },
  });
}

describe("SpaceSelect", () => {
  it("renders nothing for a single space", () => {
    const wrapper = mountSelect([TWO[0]]);

    expect(wrapper.find(".v-select").exists()).toBe(false);
  });

  it("renders nothing without spaces", () => {
    expect(mountSelect([]).find(".v-select").exists()).toBe(false);
  });

  it("renders a labelled select for several spaces", () => {
    const wrapper = mountSelect();

    expect(wrapper.find(".v-select").exists()).toBe(true);
    expect(wrapper.find("label").text()).toBe("Space");
  });

  it("reads \"All spaces\" while nothing is selected", () => {
    const wrapper = mountSelect();

    expect(wrapper.find("input").attributes("placeholder")).toBe("All spaces");
  });

  it("shows the title of a selected id", () => {
    const wrapper = mountSelect(TWO, ["payments"]);

    expect(wrapper.text()).toContain("Payments (1)");
  });

  it("marks a public space in the options", async () => {
    const wrapper = mount(SpaceSelect, {
      props: {
        modelValue: [],
        options: [
          TWO[0],
          { ...TWO[1], props: { subtitle: "Public" } },
        ],
      },
      global: { plugins: [vuetify] },
      attachTo: document.body,
    });

    await wrapper.find(".v-field").trigger("mousedown");
    await flushPromises();

    const items = Array.from(document.body.querySelectorAll(".v-list-item"));
    expect(items.map((item) => item.textContent?.trim())).toEqual([
      "Platform engineering (3)",
      "Payments (1)Public",
    ]);
    wrapper.unmount();
    document.body.innerHTML = "";
  });
});
