/**
 * Ensure the list of spaces lets those create one who may, with a
 * proposed short name, and tells the others how to get into one.
 */
import { afterEach, describe, expect, it, vi } from "vitest";

import router from "@/router";

import { meGranted } from "../support/me";
import {
  click,
  controls,
  field,
  fill,
  messageAt,
  openPage,
  refusal,
  serve,
  shown,
  spaceOut,
} from "../support/spacePages";

const mayCreate = { ...meGranted([]), may_create_spaces: true };

describe("SpacesView", () => {
  let wrapper: Awaited<ReturnType<typeof openPage>>;

  afterEach(() => {
    wrapper.unmount();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("tells somebody without a space whom to ask", async () => {
    serve({ "GET /spaces": [] });
    wrapper = await openPage("/spaces", meGranted([]));

    expect(shown()).toContain("Ask the managers of a space");
    expect(controls("New space")).toHaveLength(0);
  });

  it("creates a space and goes on to its sources", async () => {
    const answers: Record<string, unknown> = {
      "GET /spaces": [],
      "GET /me": mayCreate,
      "GET /spaces/data-team": {
        ...spaceOut("read", "manage"),
        slug: "data-team",
      },
      "GET /spaces/data-team/sources": [],
      "POST /spaces": refusal(409, "the short name 'data' is taken"),
    };
    const { changes } = serve(answers);
    wrapper = await openPage("/spaces", mayCreate);
    await click("New space");
    await fill("Name", "Data");
    expect(field("Short name").value).toBe("data");
    await click("Create space");
    expect(messageAt("Short name")).toBe("The short name 'data' is taken.");

    // A short name that was typed in no longer follows the name.
    await fill("Short name", "data-team");
    await fill("Name", "Data & Analytics");
    answers["POST /spaces"] = answers["GET /spaces/data-team"];
    await click("Create space");
    expect(changes.at(-1)).toEqual([
      "POST /spaces",
      { slug: "data-team", name: "Data & Analytics", description: "" },
    ]);
    expect(router.currentRoute.value.path).toBe("/spaces/data-team/sources");
  });
});
