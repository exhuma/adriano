/**
 * Ensure the poll-job flow requests a job, follows it with a growing
 * delay until it is done or failed (however long that takes),
 * refreshes the caller, maps every refusal code to text, and stops
 * reading once its scope ends.
 */
import { effectScope } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises } from "@vue/test-utils";

import { ApiError } from "@/api";
import {
  FRESH_MS,
  JOB_POLL_DELAYS_MS,
  MIN_OPEN_MS,
  pollErrorMessage,
  usePollJobs,
} from "@/composables/usePollJobs";
import type { PollJob } from "@/types/sources";

import { pollJob as job } from "../support/pollJob";

const requestPoll = vi.fn();
const getPollJob = vi.fn();

vi.mock("@/api/sources", () => ({
  requestPoll: (...args: unknown[]) => requestPoll(...args),
  getPollJob: (...args: unknown[]) => getPollJob(...args),
}));

function setup() {
  const refresh = vi.fn().mockResolvedValue(undefined);
  const scope = effectScope();
  const jobs = scope.run(() => usePollJobs({ refresh }))!;
  return { jobs, refresh, scope };
}

describe("usePollJobs", () => {
  beforeEach(() => {
    requestPoll.mockReset();
    getPollJob.mockReset();
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("queues a job, follows it through running to done and refreshes", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob
      .mockResolvedValueOnce(job({ state: "running" }))
      .mockResolvedValueOnce(job({ state: "done" }));
    const { jobs, refresh } = setup();

    await jobs.poll("platform", "central");
    expect(requestPoll).toHaveBeenCalledWith("platform", "central");
    expect(jobs.jobFor("platform", "central")?.state).toBe("pending");
    expect(refresh).toHaveBeenCalledTimes(1);

    await vi.advanceTimersByTimeAsync(JOB_POLL_DELAYS_MS[0]);
    expect(jobs.jobFor("platform", "central")?.state).toBe("running");
    // Once more: a runner is checked in after all.
    expect(refresh).toHaveBeenCalledTimes(2);

    await vi.advanceTimersByTimeAsync(JOB_POLL_DELAYS_MS[1]);
    expect(jobs.jobFor("platform", "central")?.state).toBe("done");
    expect(refresh).toHaveBeenCalledTimes(3);
    expect(getPollJob).toHaveBeenCalledTimes(2);
    expect(getPollJob).toHaveBeenCalledWith("platform", "job-1");
  });

  it("ends a failed job with its error and refreshes", async () => {
    requestPoll.mockResolvedValue(job());
    const error = { code: "runner_lost", message: "The runner stopped." };
    getPollJob.mockResolvedValue(job({ state: "failed", error }));
    const { jobs, refresh } = setup();

    await jobs.poll("platform");
    await vi.advanceTimersByTimeAsync(MIN_OPEN_MS);

    expect(jobs.jobFor("platform", "any")?.state).toBe("failed");
    expect(jobs.jobFor("platform", "any")?.error).toEqual(error);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("matches a job to a registration only inside its scope", async () => {
    requestPoll.mockResolvedValue(job({ source_id: "central" }));
    getPollJob.mockResolvedValue(job({ source_id: "central", state: "done" }));
    const { jobs } = setup();

    await jobs.poll("platform", "central");

    expect(jobs.jobFor("platform", "central")).not.toBeNull();
    expect(jobs.jobFor("platform", "other")).toBeNull();
    expect(jobs.jobFor("payments", "central")).toBeNull();
  });

  it("waits longer between reads, then reads at the longest delay", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job());
    const { jobs } = setup();
    await jobs.poll("platform");

    const reads: number[] = [];
    for (const delay of [...JOB_POLL_DELAYS_MS, 15000, 15000]) {
      await vi.advanceTimersByTimeAsync(delay - 1);
      const before = getPollJob.mock.calls.length;
      await vi.advanceTimersByTimeAsync(1);
      reads.push(getPollJob.mock.calls.length - before);
    }

    expect(reads).toEqual([1, 1, 1, 1, 1, 1, 1, 1, 1, 1]);
  });

  it("keeps a quick job open for the shortest time, then ends it", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job({ state: "done" }));
    const { jobs } = setup();

    await jobs.poll("platform");
    await vi.advanceTimersByTimeAsync(MIN_OPEN_MS - 1);
    expect(jobs.jobFor("platform", "x")?.state).toBe("pending");
    expect(jobs.finished.value).toBeNull();

    await vi.advanceTimersByTimeAsync(1);
    expect(jobs.jobFor("platform", "x")?.state).toBe("done");
    expect(jobs.finished.value?.state).toBe("done");
  });

  it("calls a job fresh for one second", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job());
    const { jobs } = setup();

    await jobs.poll("platform");
    await vi.advanceTimersByTimeAsync(FRESH_MS - 1);
    expect(jobs.isFresh(jobs.jobFor("platform", "x"))).toBe(true);

    await vi.advanceTimersByTimeAsync(1);
    expect(jobs.isFresh(jobs.jobFor("platform", "x"))).toBe(false);
  });

  it("keeps following a job until it settles after 20 minutes", async () => {
    requestPoll.mockResolvedValue(job());
    const settlesAt = Date.now() + 20 * 60_000;
    getPollJob.mockImplementation(async () =>
      job({ state: Date.now() < settlesAt ? "running" : "done" }),
    );
    const { jobs, refresh } = setup();
    await jobs.poll("platform");

    await vi.advanceTimersByTimeAsync(20 * 60_000 + 15_000);
    const readsWhenSettled = getPollJob.mock.calls.length;
    await vi.advanceTimersByTimeAsync(60_000);

    expect(jobs.jobFor("platform", "x")?.state).toBe("done");
    expect(refresh).toHaveBeenCalledTimes(3);
    expect(getPollJob).toHaveBeenCalledTimes(readsWhenSettled);
  });

  it("stops following a long-running job when the scope ends", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job({ state: "running" }));
    const { jobs, refresh, scope } = setup();
    await jobs.poll("platform");
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    const readsBeforeStop = getPollJob.mock.calls.length;

    scope.stop();
    await vi.advanceTimersByTimeAsync(60 * 60_000);

    expect(readsBeforeStop).toBeGreaterThan(40);
    expect(getPollJob).toHaveBeenCalledTimes(readsBeforeStop);
    expect(refresh).toHaveBeenCalledTimes(2);
  });

  it("does not read the job again once the scope has ended", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob.mockResolvedValue(job({ state: "running" }));
    const { jobs, refresh, scope } = setup();

    await jobs.poll("platform");
    scope.stop();
    await vi.advanceTimersByTimeAsync(60_000);
    await flushPromises();

    expect(getPollJob).not.toHaveBeenCalled();
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("stops following, says so and frees the button when a read fails", async () => {
    requestPoll.mockResolvedValue(job());
    getPollJob.mockRejectedValue(new ApiError(404, null));
    const { jobs } = setup();

    await jobs.poll("platform");
    await vi.advanceTimersByTimeAsync(JOB_POLL_DELAYS_MS[0]);
    await vi.advanceTimersByTimeAsync(60_000);

    expect(getPollJob).toHaveBeenCalledTimes(1);
    expect(jobs.error.value?.text).toContain("Could not read the poll's state");
    expect(jobs.jobFor("platform", "x")).toBeNull();
  });

  it("sends one whole-namespace request per namespace and reports the first refusal", async () => {
    requestPoll.mockImplementation((namespace: string) =>
      namespace === "payments"
        ? Promise.reject(
            new ApiError(403, {
              detail: "the 'operate' permission is required",
              code: "permission_required",
            }),
          )
        : Promise.resolve(job({ namespace })),
    );
    getPollJob.mockResolvedValue(job());
    const { jobs } = setup();

    await jobs.pollNamespaces(["platform", "payments"]);

    expect(requestPoll).toHaveBeenCalledTimes(2);
    expect(requestPoll).toHaveBeenCalledWith("platform", undefined);
    expect(jobs.error.value?.text).toContain("'operate' permission");
    expect(jobs.jobFor("platform", "x")).not.toBeNull();
  });

  it("is requesting only the polled target while its request is on its way", async () => {
    let resolve: (value: PollJob) => void = () => {};
    requestPoll.mockReturnValue(new Promise((done) => (resolve = done)));
    getPollJob.mockResolvedValue(job());
    const { jobs } = setup();

    const pending = jobs.poll("platform", "central");
    expect(jobs.isRequesting("platform", "central")).toBe(true);
    expect(jobs.isRequesting("platform", "other")).toBe(false);
    expect(jobs.isRequesting("payments", "central")).toBe(false);
    expect(jobs.requestingAll.value).toBe(false);
    resolve(job());
    await pending;
    expect(jobs.isRequesting("platform", "central")).toBe(false);

    const all = jobs.pollNamespaces(["platform"]);
    expect(jobs.isRequesting("platform", "other")).toBe(true);
    expect(jobs.requestingAll.value).toBe(true);
    await all;
    expect(jobs.requestingAll.value).toBe(false);
  });
});

describe("pollErrorMessage", () => {
  it("maps namespace_not_found to a reload hint", () => {
    const message = pollErrorMessage(
      new ApiError(404, { detail: "x", code: "namespace_not_found" }),
    );
    expect(message.text).toContain("namespace no longer exists");
  });

  it("maps source_not_found to a reload hint", () => {
    const message = pollErrorMessage(
      new ApiError(404, { detail: "x", code: "source_not_found" }),
    );
    expect(message.text).toContain("registration no longer exists");
  });

  it("shows the server's words for permission_required", () => {
    const message = pollErrorMessage(
      new ApiError(403, {
        detail: "the 'operate' permission is required",
        code: "permission_required",
        hint: "ask an administrator",
      }),
    );
    expect(message.text).toBe("the 'operate' permission is required");
    expect(message.hint).toBe("Ask an administrator");
  });

  it("shows detail and hint for not_pollable, with a fallback", () => {
    const explained = pollErrorMessage(
      new ApiError(409, {
        detail: "nothing is pollable",
        code: "not_pollable",
        hint: "enable a registration",
      }),
    );
    expect(explained).toEqual({
      text: "nothing is pollable",
      hint: "Enable a registration",
    });
    expect(
      pollErrorMessage(new ApiError(409, { code: "not_pollable" })).text,
    ).toContain("cannot be polled");
  });

  it("shows detail and hint for config_unavailable, with a fallback", () => {
    const explained = pollErrorMessage(
      new ApiError(503, {
        detail: "catalog file not loaded",
        code: "config_unavailable",
        hint: "fix it",
      }),
    );
    expect(explained).toEqual({ text: "catalog file not loaded", hint: "Fix it" });
    expect(
      pollErrorMessage(new ApiError(503, { code: "config_unavailable" })).text,
    ).toContain("configuration is not loaded");
  });

  it("falls back to a 403 message and then to a connection message", () => {
    expect(pollErrorMessage(new ApiError(403, null)).text).toContain(
      "permission",
    );
    expect(pollErrorMessage(new ApiError(500, null)).text).toContain(
      "Could not start the poll",
    );
    expect(pollErrorMessage(new Error("offline")).text).toContain(
      "Could not start the poll",
    );
  });
});
