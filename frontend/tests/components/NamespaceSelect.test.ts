/**
 * Ensure the namespace select appears only when there is more than one
 * namespace to choose from, and offers titles while the model holds ids.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import NamespaceSelect from "@/components/NamespaceSelect.vue";
import vuetify from "@/plugins/vuetify";

const TWO = [
  { title: "Platform engineering (3)", value: "platform" },
  { title: "Payments (1)", value: "payments" },
];

function mountSelect(options = TWO, modelValue: string[] = []) {
  return mount(NamespaceSelect, {
    props: { modelValue, options },
    global: { plugins: [vuetify] },
  });
}

describe("NamespaceSelect", () => {
  it("renders nothing for a single namespace", () => {
    const wrapper = mountSelect([TWO[0]]);

    expect(wrapper.find(".v-select").exists()).toBe(false);
  });

  it("renders nothing without namespaces", () => {
    expect(mountSelect([]).find(".v-select").exists()).toBe(false);
  });

  it("renders a labelled select for several namespaces", () => {
    const wrapper = mountSelect();

    expect(wrapper.find(".v-select").exists()).toBe(true);
    expect(wrapper.find("label").text()).toBe("Namespace");
  });

  it("reads \"All namespaces\" while nothing is selected", () => {
    const wrapper = mountSelect();

    expect(wrapper.find("input").attributes("placeholder")).toBe("All namespaces");
  });

  it("shows the title of a selected id", () => {
    const wrapper = mountSelect(TWO, ["payments"]);

    expect(wrapper.text()).toContain("Payments (1)");
  });

  it("marks a public namespace in the options", async () => {
    const wrapper = mount(NamespaceSelect, {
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
