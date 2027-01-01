/**
 * Ensure the pages of a space offer what the caller may do there and no
 * more, send what was entered, and show what the server answered.
 */
import { afterEach, describe, expect, it, vi } from "vitest";

import router from "@/router";
import type { ManagedSourceOut } from "@/types/sources";

import { anonymousMe, meGranted } from "../support/me";
import {
  click,
  controls,
  field,
  fill,
  managedSource,
  messageAt,
  openPage,
  refusal,
  serve,
  settle,
  shown,
  spaceOut,
} from "../support/spacePages";

const reader = meGranted(["read"], "platform");
const managed = spaceOut("read", "review", "manage");
const alice = {
  user_id: "alice",
  display_name: "Alice",
  permissions: ["read", "review", "manage"],
  joined_at: "2026-01-01T00:00:00Z",
};
const bob = { ...alice, user_id: "bob", display_name: "Bob" };

describe("SpaceView", () => {
  let wrapper: Awaited<ReturnType<typeof openPage>>;

  afterEach(() => {
    wrapper.unmount();
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
  });

  const tabs = () =>
    [...document.querySelectorAll('[role="tab"]')].map((tab) =>
      tab.textContent!.trim(),
    );

  it("offers a manager the settings and the runners", async () => {
    serve({ "GET /spaces/platform": managed });
    wrapper = await openPage("/spaces/platform");

    expect(tabs()).toEqual(["Overview", "People", "Sources", "Runners"]);
    expect(controls("Save")).toHaveLength(1);
    expect(controls("Delete space")).toHaveLength(1);
  });

  it("shows a reader the same without anything to change", async () => {
    const { urls } = serve({
      "GET /spaces/platform": spaceOut("read"),
      "GET /spaces/platform/members": [bob],
      "GET /spaces/platform/roles": [],
      "GET /sources": [managedSource({ problems: null })],
    });
    wrapper = await openPage("/spaces/platform", reader);
    expect(tabs()).toEqual(["Overview", "People", "Sources"]);
    expect(controls("Save")).toHaveLength(0);
    expect(controls("Delete space")).toHaveLength(0);

    await router.push("/spaces/platform/people");
    await settle();
    expect(shown()).toContain("Bob");
    expect(controls("Invite somebody")).toHaveLength(0);
    expect(controls("Link a role")).toHaveLength(0);

    await router.push("/spaces/platform/sources");
    await settle();
    expect(shown()).toContain("central");
    expect(controls("Add a source")).toHaveLength(0);
    expect(shown()).not.toContain("Sync now");

    await router.push("/spaces/platform/runners");
    await settle();
    expect(shown()).toContain("Only for managers");
    // Requests that only a manager may send would be refused.
    expect(urls.filter((url) => /invitations|runners/.test(url))).toEqual([]);
  });

  it("shows a visitor what a public space is, without tabs", async () => {
    serve({
      "GET /spaces/platform": { ...spaceOut(), visibility: "public" },
    });
    wrapper = await openPage("/spaces/platform", anonymousMe("platform"));

    expect(shown()).toContain("Platform engineering");
    expect(tabs()).toEqual([]);
  });

  it("doesn't tell a hidden space from none", async () => {
    serve({});
    wrapper = await openPage("/spaces/secret", reader);

    expect(shown()).toContain("Space not found");
  });

  it("saves the settings and keeps them after a refusal", async () => {
    const answers: Record<string, unknown> = {
      "GET /spaces/platform": managed,
      "PUT /spaces/platform": refusal(422, "name: must not be empty"),
    };
    const { changes } = serve(answers);
    wrapper = await openPage("/spaces/platform", {
      ...meGranted(["read", "review", "manage"], "platform"),
      is_admin: true,
    });
    await fill("Name", " ");
    await fill("Description", "Ours.");
    field("Public").click();
    await click("Save");

    expect(messageAt("Name")).toBe("Must not be empty.");
    expect(shown()).not.toContain("Saved.");
    expect(field("Description").value).toBe("Ours.");

    answers["PUT /spaces/platform"] = (body: object) => ({
      ...managed,
      ...body,
    });
    await fill("Name", "Platform");
    await click("Save");

    expect(changes.at(-1)).toEqual([
      "PUT /spaces/platform",
      {
        name: "Platform",
        description: "Ours.",
        visibility: "public",
        approval_required: true,
        allow_self_approval: false,
        accepts_shared_runners: true,
      },
    ]);
    expect(shown()).toContain("Saved.");
    expect(document.querySelector("h1")!.textContent!.trim()).toBe("Platform");
  });

  it("lets only an admin open a space to others", async () => {
    serve({ "GET /spaces/platform": managed });
    wrapper = await openPage("/spaces/platform");
    expect(field("Public").disabled).toBe(true);
    expect(field("Everybody signed in").disabled).toBe(true);
    expect(field("Members only").disabled).toBe(false);
  });

  it("deletes a space only after its short name was typed", async () => {
    const { changes } = serve({
      "GET /spaces/platform": managed,
      "GET /spaces": [],
      "DELETE /spaces/platform": null,
    });
    wrapper = await openPage("/spaces/platform");
    await click("Delete space");
    await click("Delete space");
    expect(messageAt("Type platform")).toContain("Type platform to go on.");
    expect(changes).toEqual([]);

    await fill("Type platform", "platform");
    await click("Delete space");
    expect(changes).toEqual([["DELETE /spaces/platform", undefined]]);
    expect(router.currentRoute.value.path).toBe("/spaces");
  });

  it("says what to do with a space that has to stay", async () => {
    serve({
      "GET /spaces/platform": managed,
      "DELETE /spaces/platform": refusal(
        409,
        "this space can't be deleted",
        "space_has_verdicts",
      ),
    });
    wrapper = await openPage("/spaces/platform");
    await click("Delete space");
    await fill("Type platform", "platform");
    await click("Delete space");

    expect(shown()).toContain("This space can't be deleted.");
    expect(shown()).toContain("To take the space out of use");
    expect(router.currentRoute.value.path).toBe("/spaces/platform");
  });

  describe("sources", () => {
    const open = (sources: ManagedSourceOut[], more: object = {}) => {
      const answers: Record<string, unknown> = {
        "GET /spaces/platform": managed,
        "GET /spaces/platform/sources": sources,
        "GET /spaces/platform/runners": [],
        ...more,
      };
      return { answers, ...serve(answers) };
    };

    it("adds the first source, with a refusal at its field", async () => {
      const { answers, changes } = open([], {
        "POST /spaces/platform/sources": refusal(
          422,
          "url: String should match pattern '^https'",
        ),
      });
      wrapper = await openPage("/spaces/platform/sources");
      expect(shown()).toContain("No sources yet");
      await click("Add a source");
      await fill("Name", "shop");
      await fill("Address", "shop.git");
      await click("Add source");
      expect(messageAt("Address")).toContain("https://");
      expect(field("Name").value).toBe("shop");

      const url = "https://git.example.org/shop.git";
      answers["POST /spaces/platform/sources"] = managedSource();
      answers["GET /spaces/platform/sources"] = [managedSource()];
      await fill("Address", url);
      await click("Add source");
      expect(changes.at(-1)).toEqual([
        "POST /spaces/platform/sources",
        {
          adapter: "git",
          name: "shop",
          settings: { url, ref: null, path: "" },
          credential: { kind: "none" },
          runner_id: null,
          interval_seconds: 300,
        },
      ]);
      expect(controls("Edit central")).toHaveLength(1);
    });

    it("shows the server's order after moving a source", async () => {
      const first = managedSource();
      const second = managedSource({ id: "s-2", name: "legacy" });
      const { answers, changes } = open([first, second], {
        "PUT /spaces/platform/sources/order": () => {
          answers["GET /spaces/platform/sources"] = [second, first];
        },
      });
      wrapper = await openPage("/spaces/platform/sources");
      const names = () =>
        [...document.querySelectorAll("h2")].map((h) => h.textContent!.trim());
      expect(names()).toEqual(["central", "legacy"]);
      await click("Move legacy up");

      expect(changes).toEqual([
        ["PUT /spaces/platform/sources/order", { order: ["s-2", "s-1"] }],
      ]);
      expect(names()).toEqual(["legacy", "central"]);
    });

    it("shows a new push token once, and never in the script", async () => {
      const token = {
        id: "t-1",
        name: "CI",
        created_at: "2026-01-01T00:00:00Z",
        last_used_at: null,
      };
      const { changes } = open([managedSource()], {
        "GET /spaces/platform/sources/s-1/push-tokens": [token],
        "POST /spaces/platform/sources/s-1/push-tokens": {
          ...token,
          token: "push_s3cret",
        },
      });
      wrapper = await openPage("/spaces/platform/sources/s-1/push-tokens");
      expect(shown()).toContain("--arg project 'team/shop'");
      await click("New push token");
      await fill("Name", "CI");
      await click("Create token");

      expect(changes).toEqual([
        ["POST /spaces/platform/sources/s-1/push-tokens", { name: "CI" }],
      ]);
      expect(shown().split("push_s3cret")).toHaveLength(2);
      await click("Done");
      await vi.waitFor(() =>
        expect(document.body.innerHTML).not.toContain("push_s3cret"),
      );
      await click("New push token");
      expect(field("Name").value).toBe("");
      expect(shown()).not.toContain("push_s3cret");
    });
  });

  describe("people", () => {
    const people = {
      "GET /spaces/platform": managed,
      "GET /spaces/platform/members": [alice, bob],
      "GET /spaces/platform/roles": [],
      "GET /spaces/platform/invitations": [],
    };

    it("lets only an administrator link roles", async () => {
      serve(people);
      wrapper = await openPage("/spaces/platform/people");
      expect(controls("Invite somebody")).toHaveLength(1);
      expect(controls("Link a role")).toHaveLength(0);
      wrapper.unmount();

      serve(people);
      wrapper = await openPage("/spaces/platform/people", {
        ...meGranted(["manage"], "platform"),
        is_admin: true,
      });
      expect(controls("Link a role")).toHaveLength(1);
    });

    it("invites with a link that is shown once", async () => {
      const { changes } = serve({
        ...people,
        "POST /spaces/platform/invitations": {
          id: "i-1",
          note: "",
          permissions: ["read", "review"],
          expires_at: "2099-01-01T00:00:00Z",
          token: "s3cret",
          path: "/invitation#s3cret",
        },
      });
      wrapper = await openPage("/spaces/platform/people");
      await click("Invite somebody");
      field("Review").click();
      await click("Create link");

      expect(changes).toEqual([
        [
          "POST /spaces/platform/invitations",
          { permissions: ["read", "review"], note: "" },
        ],
      ]);
      expect(shown()).toContain(`${window.location.origin}/invitation#s3cret`);
      await click("Done");
      await vi.waitFor(() =>
        expect(document.body.innerHTML).not.toContain("s3cret"),
      );
    });

    it("keeps the last manager and says why", async () => {
      serve({
        ...people,
        "DELETE /spaces/platform/members/alice": refusal(
          409,
          "a space needs a manager",
        ),
      });
      wrapper = await openPage("/spaces/platform/people");
      await click("Leave space");
      await click("Leave space");

      expect(shown()).toContain("A space needs a manager.");
      expect(router.currentRoute.value.path).toBe("/spaces/platform/people");
    });

    it("takes the management away after giving it up", async () => {
      const answers: Record<string, unknown> = {
        ...people,
        "PUT /spaces/platform/members/alice": () => {
          answers["GET /spaces/platform"] = spaceOut("read", "review");
          return alice;
        },
      };
      const { changes } = serve(answers);
      wrapper = await openPage("/spaces/platform/people");
      await click("Change what Alice may do");
      field("Manage").click();
      await click("Save");

      expect(changes).toEqual([
        [
          "PUT /spaces/platform/members/alice",
          { permissions: ["read", "review"] },
        ],
      ]);
      expect(controls("Invite somebody")).toHaveLength(0);
      expect(tabs()).not.toContain("Runners");
    });
  });
});
