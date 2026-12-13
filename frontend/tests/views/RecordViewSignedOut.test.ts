/**
 * Ensure the record page at the published level -- what a signed-out
 * visitor (or a signed-in caller without read access) sees of a
 * public namespace: no reviewer, comment or provenance in the history,
 * no freshness, no controls to decide, "Sign in to compare" instead of
 * the diff for a visitor and nothing for a signed-in caller, and the
 * server's hint on a 404.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import vuetify from "@/plugins/vuetify";
import { useMe } from "@/composables/useMe";
import type { RecordDetail } from "@/types/records";
import RecordView from "@/views/RecordView.vue";
import { baseDetail } from "../support/recordDetail";

const getRecord = vi.fn();
const getRecordDiff = vi.fn();
const getMe = vi.fn();

vi.mock("@/api/records", () => ({
  getRecord: (...args: unknown[]) => getRecord(...args),
  getRecordDiff: (...args: unknown[]) => getRecordDiff(...args),
}));

vi.mock("@/api/auth", () => ({ getMe: (...args: unknown[]) => getMe(...args) }));

vi.mock("@/config", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/config")>()),
  oidcEnabled: true,
}));

const visitor = {
  signed_in: false,
  issuer: null,
  subject: null,
  display: null,
  email: null,
  roles: [],
  namespaces: [
    {
      id: "platform",
      title: "Platform",
      public: true,
      permissions: [],
      reviewer: { eligible: false, reason: "not signed in" },
    },
  ],
};

/** The published level: an accepted decision with a redacted history,
 *  an earlier revision, no source state and no way to decide. */
function publishedDetail(): RecordDetail {
  const detail = baseDetail();
  detail.metadata.kind = "published";
  detail.metadata.previous_digest = "sha256-v1:old";
  return {
    ...detail,
    freshness: null,
    diff_available: false,
    approval: {
      ...detail.approval,
      state: "accepted",
      redacted: true,
      can_decide: false,
      decide_blocked_code: "anonymous",
      decide_blocked_reason: "not signed in: sign in as a reviewer to decide",
      history: [
        {
          id: "77777777-7777-7777-7777-777777777777",
          digest: "sha256-v1:abc",
          current_digest: true,
          action: "accepted",
          actor_issuer: null,
          actor_subject: null,
          actor_display: null,
          comment: null,
          policy_id: "global",
          policy_version: 1,
          provenance: null,
          created_at: "2026-01-01T00:00:00Z",
        },
      ],
    },
  };
}

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: "/", component: { template: "<div />" } },
      { path: "/ns/:ns/records/:uuid", component: RecordView, props: true },
    ],
  });
  await router.push("/ns/platform/records/22222222-2222-2222-2222-222222222222");
  await router.isReady();
  const wrapper = mount(RecordView, {
    props: { namespace: "platform", uuid: "22222222-2222-2222-2222-222222222222" },
    global: { plugins: [router, vuetify] },
  });
  await flushPromises();
  return wrapper;
}

function buttons(wrapper: Awaited<ReturnType<typeof mountPage>>): string[] {
  return wrapper.findAll("button").map((b) => b.text());
}

describe("RecordView at the published level", () => {
  beforeEach(async () => {
    getMe.mockResolvedValue(visitor);
    await useMe().load();
  });

  afterEach(() => {
    useMe().clear();
    vi.resetAllMocks();
  });

  it("hides the reviewer, comment and provenance columns and says who sees them", async () => {
    getRecord.mockResolvedValue(publishedDetail());

    const wrapper = await mountPage();
    const headers = wrapper.findAll("th").map((th) => th.text());

    expect(headers).toEqual(["Action", "When", "Content"]);
    expect(wrapper.text()).toContain(
      "Reviewer names and comments are shown to readers of the namespace.",
    );
    expect(wrapper.text()).toContain("Accepted");
  });

  it("offers a signed-out visitor Sign in beside the history note and in place of the diff", async () => {
    getRecord.mockResolvedValue(publishedDetail());

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain("Sign in to compare revisions.");
    expect(buttons(wrapper).filter((text) => text === "Sign in")).toHaveLength(2);
    expect(wrapper.text()).not.toContain("Compare from");
    expect(getRecordDiff).not.toHaveBeenCalled();
  });

  it("shows nothing about comparing to a signed-in caller who cannot compare", async () => {
    getMe.mockResolvedValue({ ...visitor, signed_in: true, display: "Bob" });
    await useMe().load();
    getRecord.mockResolvedValue(publishedDetail());

    const wrapper = await mountPage();

    expect(wrapper.text()).not.toContain("Sign in to compare");
    expect(buttons(wrapper)).not.toContain("Sign in");
    expect(wrapper.text()).toContain(
      "Reviewer names and comments are shown to readers of the namespace.",
    );
    expect(getRecordDiff).not.toHaveBeenCalled();
  });

  it("shows no decide buttons and the sign-in reason", async () => {
    getRecord.mockResolvedValue(publishedDetail());

    const wrapper = await mountPage();

    expect(buttons(wrapper)).not.toContain("Accept");
    expect(buttons(wrapper)).not.toContain("Reject");
    expect(wrapper.text()).toContain("Sign in as a reviewer to decide this.");
  });

  it("hides the freshness block and the stale banner without source state", async () => {
    getRecord.mockResolvedValue(publishedDetail());

    const wrapper = await mountPage();

    expect(wrapper.text()).not.toContain("Freshness");
    expect(wrapper.text()).not.toContain("Last indexed");
    expect(wrapper.text()).toContain("Provenance");
  });

  it("renders without competing candidates, siblings or divergence", async () => {
    getRecord.mockResolvedValue(publishedDetail());

    const wrapper = await mountPage();

    expect(wrapper.text()).not.toContain("Competing candidates");
    expect(wrapper.text()).not.toContain("Other revisions");
    expect(wrapper.text()).toContain("Use PostgreSQL");
  });

  it("shows the 404 hint with a Sign in button to a signed-out visitor", async () => {
    getRecord.mockRejectedValue(
      new ApiError(404, {
        detail: "record not found",
        code: "record_not_found",
        hint: "sign in to see more",
      }),
    );

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain("Record not found");
    expect(wrapper.text()).toContain("sign in to see more");
    expect(buttons(wrapper)).toContain("Sign in");
  });

  it("shows no hint when the 404 carries none", async () => {
    getRecord.mockRejectedValue(new ApiError(404, { detail: "record not found" }));

    const wrapper = await mountPage();

    expect(wrapper.text()).toContain("Record not found");
    expect(wrapper.text()).not.toContain("sign in to see more");
  });
});

describe("RecordView with the diff available", () => {
  afterEach(() => {
    useMe().clear();
    vi.resetAllMocks();
  });

  it("loads the diff panel and no sign-in prompt for a reader", async () => {
    getMe.mockResolvedValue({ ...visitor, signed_in: true, display: "Alice" });
    await useMe().load();
    const detail = baseDetail();
    detail.metadata.previous_digest = "sha256-v1:old";
    getRecord.mockResolvedValue(detail);
    getRecordDiff.mockResolvedValue({
      namespace: "platform",
      adr_uuid: detail.metadata.adr_uuid,
      base: null,
      target: { digest: "sha256-v1:abc", label: "current revision", decided_at: null },
      reason: "no_prior_revision",
      unified_diff: "",
      identical: false,
      lines_added: 0,
      lines_removed: 0,
    });

    const wrapper = await mountPage();

    expect(getRecordDiff).toHaveBeenCalledOnce();
    expect(wrapper.text()).not.toContain("Sign in to compare");
  });
});
