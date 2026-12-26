/** Golden pin of RecordView: detail, erratum, lifecycle, error ladder. */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/api";
import { useMe } from "@/composables/useMe";

import { mountRecordView } from "../support/mountRecordView";
import { baseDetail } from "../support/recordDetail";

const getRecord = vi.fn();
const getRecordDiff = vi.fn();
const getMe = vi.fn();

vi.mock("@/api/records", () => ({
  getRecord: (...a: unknown[]) => getRecord(...a),
  getRecordDiff: (...a: unknown[]) => getRecordDiff(...a),
}));
vi.mock("@/api/auth", () => ({ getMe: (...a: unknown[]) => getMe(...a) }));

function alertText(wrapper: { findAll: (s: string) => { text: () => string }[] }) {
  return wrapper
    .findAll('[role="alert"]')
    .map((a) => a.text())
    .filter((t) => t !== "")
    .join(" | ");
}

describe("golden: RecordView", () => {
  beforeEach(() => {
    useMe().clear();
    getRecordDiff.mockResolvedValue({
      namespace: "platform",
      adr_uuid: "x",
      base: null,
      target: { digest: "d", label: "current revision", decided_at: null },
      reason: "no_prior_revision",
      unified_diff: "",
      identical: false,
      lines_added: 0,
      lines_removed: 0,
    });
  });
  afterEach(() => vi.resetAllMocks());

  it("renders the decision detail: h1, body, banner-free", async () => {
    getRecord.mockResolvedValue(baseDetail());
    const wrapper = await mountRecordView();
    expect(wrapper.find("h1").text()).toBe("Use PostgreSQL");
    expect(wrapper.text()).toContain("Body");
    expect(wrapper.text()).not.toContain("This decision is obsolete");
    expect(wrapper.text()).not.toContain("This is a draft");
    expect(wrapper.text()).not.toContain("This is an erratum for");
  });

  it("requests the record by namespace and uuid props", async () => {
    getRecord.mockResolvedValue(baseDetail());
    await mountRecordView();
    expect(getRecord).toHaveBeenCalledWith(
      "platform",
      "22222222-2222-2222-2222-222222222222",
      undefined,
    );
  });

  it("erratum: banner with resolved target and 'Erratum for' title", async () => {
    const detail = baseDetail();
    detail.metadata.record_kind = "erratum";
    detail.metadata.title = "Erratum: Consequences";
    detail.erratum_for = {
      namespace: "platform",
      uuid: "55555555-5555-5555-5555-555555555555",
      title: "Use PostgreSQL",
      resolved: true,
    };
    getRecord.mockResolvedValue(detail);
    const wrapper = await mountRecordView();
    expect(wrapper.text()).toContain("This is an erratum for");
    expect(wrapper.find("h1").text()).toBe("Erratum for Use PostgreSQL");
  });

  it("erratum with unresolved target: unknown-decision banner, stored title", async () => {
    const detail = baseDetail();
    detail.metadata.record_kind = "erratum";
    detail.metadata.title = "Erratum: orphan";
    detail.erratum_for = {
      namespace: "platform",
      uuid: "55555555-5555-5555-5555-555555555555",
      title: null,
      resolved: false,
    } as never;
    getRecord.mockResolvedValue(detail);
    const wrapper = await mountRecordView();
    expect(wrapper.text()).toContain("This is an erratum for an unknown decision");
    expect(wrapper.find("h1").text()).toBe("Erratum: orphan");
  });

  it("draft notice", async () => {
    const detail = baseDetail();
    detail.metadata.draft = true;
    getRecord.mockResolvedValue(detail);
    const wrapper = await mountRecordView();
    expect(wrapper.text()).toContain("This is a draft.");
  });

  it.each([
    ["obsoleted", "obsoleted_by", "This decision is obsolete, see"],
    ["updated", "updated_by", "This decision was updated, see"],
  ] as const)("lifecycle notice for %s", async (status, linkType, text) => {
    const detail = baseDetail();
    detail.status = status;
    detail.inbound_links = [
      {
        link_type: linkType,
        source_namespace: "platform",
        restricted: false,
        source_uuid: "33333333-3333-3333-3333-333333333333",
        source_title: "Newer ADR",
        draft: false,
      },
    ];
    getRecord.mockResolvedValue(detail);
    const wrapper = await mountRecordView();
    expect(wrapper.text()).toContain(text);
    expect(wrapper.text()).toContain("Newer ADR");
  });

  it("obsoleted without a link shows no lifecycle notice", async () => {
    const detail = baseDetail();
    detail.status = "obsoleted";
    getRecord.mockResolvedValue(detail);
    const wrapper = await mountRecordView();
    expect(wrapper.text()).not.toContain("This decision is obsolete");
  });

  it("loading text while pending", async () => {
    getRecord.mockReturnValue(new Promise(() => {}));
    const wrapper = await mountRecordView();
    // Shown only after a second.
    await vi.waitFor(
      () => expect(wrapper.text()).toContain("Loading record…"),
      { timeout: 3000 },
    );
  });

  it("404: not-found page with heading and text", async () => {
    getRecord.mockRejectedValue(new ApiError(404, { detail: "nope" }));
    const wrapper = await mountRecordView();
    expect(wrapper.text()).toContain("Record not found");
    expect(wrapper.text()).toContain(
      "This record does not exist, or has been removed from the catalog.",
    );
    expect(alertText(wrapper)).toBe("");
  });

  it("403: 'No access' with server detail", async () => {
    getRecord.mockRejectedValue(new ApiError(403, { detail: "need read" }));
    const wrapper = await mountRecordView();
    const t = alertText(wrapper);
    expect(t).toContain("No access");
    expect(t).toContain("need read");
  });

  it("403 without detail: generic permission text", async () => {
    getRecord.mockRejectedValue(new ApiError(403, null));
    const wrapper = await mountRecordView();
    expect(alertText(wrapper)).toContain(
      "You don't have permission to do this. Ask an administrator for a role that grants it.",
    );
  });

  it("load failed with status / network", async () => {
    getRecord.mockRejectedValue(new ApiError(500, null));
    let wrapper = await mountRecordView();
    let t = alertText(wrapper);
    expect(t).toContain("Couldn't load this record");
    expect(t).toContain(
      "The record could not be loaded (status 500). Check your connection and try again.",
    );
    getRecord.mockRejectedValue(new TypeError("x"));
    wrapper = await mountRecordView();
    t = alertText(wrapper);
    expect(t).toContain("The record could not be loaded. Check your connection and try again.");
  });

  it("Retry reloads the record", async () => {
    getRecord.mockRejectedValueOnce(new ApiError(500, null));
    const wrapper = await mountRecordView();
    getRecord.mockResolvedValue(baseDetail());
    await wrapper
      .findAll("button")
      .find((b) => b.text().includes("Retry"))!
      .trigger("click");
    await (await import("@vue/test-utils")).flushPromises();
    expect(wrapper.find("h1").text()).toBe("Use PostgreSQL");
  });
});
