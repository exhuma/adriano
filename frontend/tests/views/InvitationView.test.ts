/**
 * Ensure the token of an invitation leaves the address at once, survives
 * the sign-in in this tab only, travels in request bodies only, and is
 * forgotten as soon as it is of no more use.
 */
import { flushPromises } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { dropInvitation } from "@/composables/useInvitation";
import router from "@/router";
import type { Permission } from "@/types/auth";

import { meGranted } from "../support/me";
import {
  click,
  openPage,
  refusal,
  serve,
  shown,
  spaceOut,
} from "../support/spacePages";

const TOKEN = "invite_s3cret";
const LINK = `/invitation#${TOKEN}`;
const newcomer = meGranted([]);

const offer = (...permissions: Permission[]) => ({
  slug: "platform",
  name: "Platform engineering",
  description: "",
  permissions,
  expires_at: "2099-01-01T00:00:00Z",
});

/** Everything in the browser that could still hold the token. */
const traces = () =>
  JSON.stringify([
    { ...sessionStorage },
    { ...localStorage },
    window.location.href,
    window.history.state,
  ]);

describe("InvitationView", () => {
  let wrapper: Awaited<ReturnType<typeof openPage>> | undefined;

  beforeEach(() => router.push("/admin"));

  afterEach(() => {
    wrapper?.unmount();
    wrapper = undefined;
    dropInvitation();
    vi.unstubAllGlobals();
  });

  it("keeps the token out of the address, but over the sign-in", async () => {
    await router.push(LINK);

    expect(window.location.href).not.toContain(TOKEN);
    expect(JSON.stringify(window.history.state)).not.toContain(TOKEN);

    // The sign-in leaves the page, so everything in memory is lost.
    vi.resetModules();
    const { useInvitation } = await import("@/composables/useInvitation");
    expect(useInvitation().token.value).toBe(TOKEN);
  });

  it("shows the offer, accepts it and opens the space", async () => {
    const { changes, urls } = serve({
      "POST /invitations/lookup": offer("read", "review"),
      "POST /invitations/accept": spaceOut("read", "review"),
      "GET /spaces/platform": spaceOut("read", "review"),
      "GET /me": meGranted(["read", "review"], "platform"),
    });
    wrapper = await openPage(LINK, newcomer);

    expect(shown()).toContain("Join “Platform engineering”?");
    expect(shown()).toContain("Read, Review");
    await click("Accept");

    expect(changes).toEqual([
      ["POST /invitations/lookup", { token: TOKEN }],
      ["POST /invitations/accept", { token: TOKEN }],
    ]);
    expect(router.currentRoute.value.path).toBe("/spaces/platform");
    expect(urls.join()).not.toContain(TOKEN);
    expect(traces()).not.toContain(TOKEN);
  });

  it("forgets the token when the invitation is declined", async () => {
    const { changes } = serve({ "POST /invitations/lookup": offer("read") });
    wrapper = await openPage(LINK, newcomer);
    await click("Decline");

    expect(shown()).toContain("You haven't joined the space");
    expect(changes).toHaveLength(1);
    expect(traces()).not.toContain(TOKEN);
  });

  it("forgets a token that doesn't work any more", async () => {
    serve({
      "POST /invitations/lookup": refusal(404, "the invitation was used"),
    });
    wrapper = await openPage(LINK, newcomer);

    expect(shown()).toContain("This invitation doesn't work any more");
    expect(shown()).toContain("The invitation was used.");
    expect(traces()).not.toContain(TOKEN);
  });

  it("keeps the token when the server can't be reached", async () => {
    const answers: Record<string, unknown> = {
      "POST /invitations/lookup": refusal(503, "down"),
    };
    serve(answers);
    wrapper = await openPage(LINK, newcomer);
    expect(shown()).toContain("Couldn't load the invitation");

    answers["POST /invitations/lookup"] = offer("read");
    await click("Retry");
    expect(shown()).toContain("Join “Platform engineering”?");
  });

  it("does not let a member use up what adds nothing", async () => {
    const { changes } = serve({
      "POST /invitations/lookup": offer("read"),
      "GET /spaces/platform/members": [
        {
          user_id: "alice",
          display_name: "Alice",
          permissions: ["read", "review"],
          joined_at: "2026-01-01T00:00:00Z",
        },
      ],
      "GET /spaces/platform": spaceOut("read", "review"),
    });
    wrapper = await openPage(LINK, meGranted(["read"], "platform"));

    expect(shown()).toContain("You are already a member");
    expect(shown()).not.toContain("Accept");
    await click("Open the space");
    await flushPromises();

    expect(router.currentRoute.value.path).toBe("/spaces/platform");
    expect(changes).toHaveLength(1);
  });
});
