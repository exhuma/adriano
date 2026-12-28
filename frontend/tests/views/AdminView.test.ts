/**
 * Ensure admins manage the shared runners and appoint managers, knowing
 * what that gives away, and that nobody else gets that far.
 */
import { afterEach, describe, expect, it, vi } from "vitest";

import { meGranted } from "../support/me";
import {
  click,
  fill,
  messageAt,
  openPage,
  refusal,
  serve,
  shown,
} from "../support/spacePages";

const admin = { ...meGranted([]), is_admin: true };

describe("AdminView", () => {
  let wrapper: Awaited<ReturnType<typeof openPage>>;

  afterEach(() => {
    wrapper.unmount();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  it("asks the server for nothing if the caller is no admin", async () => {
    const { urls } = serve({});
    wrapper = await openPage("/admin", meGranted(["manage"], "platform"));

    expect(shown()).toContain("Only for admins");
    expect(urls).toEqual([]);
  });

  it("creates a shared runner and shows its token once", async () => {
    const { changes } = serve({
      "GET /runners": [],
      "POST /runners": { id: "r-1", name: "main", token: "run_s3cret" },
    });
    wrapper = await openPage("/admin", admin);
    await click("New runner");
    await fill("Name", "main");
    await click("Create runner");

    expect(changes).toEqual([["POST /runners", { name: "main" }]]);
    expect(shown()).toContain("PURVEYOR_RUNNER_TOKEN=run_s3cret");
    await click("Done");
    await vi.waitFor(() =>
      expect(document.body.innerHTML).not.toContain("run_s3cret"),
    );
  });

  it("appoints a manager and says what it gives them", async () => {
    const answers: Record<string, unknown> = {
      "GET /runners": [],
      "GET /me": admin,
      "POST /spaces/nope/managers": refusal(404, "there is no space 'nope'"),
      "POST /spaces/platform/managers": null,
    };
    const { changes } = serve(answers);
    wrapper = await openPage("/admin", admin);
    expect(shown()).toContain("can read everything in the space");
    await fill("Short name of the space", "nope");
    await fill("User id", "u-1");
    await fill("Name", "Bob");
    await click("Appoint");
    expect(messageAt("Short name of the space")).toBe(
      "There is no space 'nope'.",
    );

    await fill("Short name of the space", "platform");
    await click("Appoint");
    expect(changes.at(-1)).toEqual([
      "POST /spaces/platform/managers",
      { user_id: "u-1", display_name: "Bob" },
    ]);
    expect(shown()).toContain("Bob is now a manager of platform.");
  });
});
