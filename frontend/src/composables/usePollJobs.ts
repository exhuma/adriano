/**
 * Poll jobs of the Sources page: request a poll, follow the job until
 * it is done or failed with a growing delay between reads, then let
 * the caller refresh its list. A poll runs in the namespace's ingest
 * runner, so the request only queues a job (HTTP 202).
 *
 * Every timer is cleared when the calling scope ends (a component
 * unmounting), so no read happens after the view is gone.
 */
import { computed, onScopeDispose, ref, shallowRef, type ComputedRef, type Ref } from "vue";

import { ApiError } from "@/api";
import { getPollJob, requestPoll } from "@/api/sources";
import type { PollJob } from "@/types/sources";
import { errorCode, errorDetail, errorHint, forbiddenText } from "@/utils/apiErrors";
import { jobErrorLabel } from "@/utils/labels";

/** Delays between two reads of a job; the last one repeats until
 *  the job settles (a poll may run for up to 30 minutes, and a queued
 *  job may wait longer). The first three fit into `FRESH_MS`, so the
 *  state is known when it is shown. */
export const JOB_POLL_DELAYS_MS = [
  250, 250, 400, 1100, 2000, 4000, 8000, 15000,
];

/** How long a new job counts as fresh: a live runner normally takes
 *  it at once, so the page says "Polling…" and not "Queued". */
export const FRESH_MS = 1000;

/** Shortest time a job is shown as open, so that a quick poll does
 *  not make the button flash. */
export const MIN_OPEN_MS = 500;

/** A refusal as the page shows it: what happened and, when the
 *  server explains it, how to recover. */
export interface PollMessage {
  text: string;
  /** The server's remedy, or why a job failed, on its own line. */
  hint?: string;
}

/** What the composable needs from its caller. */
export interface PollJobsOptions {
  /** Called once a job is queued, when a runner starts it (the runner
   *  list may have changed) and when it settles (the sources have). */
  refresh: () => Promise<void> | void;
}

/** What `usePollJobs` returns. */
export interface PollJobs {
  /** Whether a request for whole namespaces is on its way. */
  requestingAll: ComputedRef<boolean>;
  /** Whether a request that covers a registration is on its way. */
  isRequesting: (namespaceId: string, sourceId: string) => boolean;
  /** The latest refusal or failed job, or `null`. */
  error: Ref<PollMessage | null>;
  /** The latest job that finished, or `null`. */
  finished: Ref<PollJob | null>;
  /** The newest job of this visit that covers a registration. */
  jobFor: (namespaceId: string, sourceId: string) => PollJob | null;
  /** Whether a job was requested less than `FRESH_MS` ago. */
  isFresh: (job: PollJob | null) => boolean;
  /** Request a poll of one registration, or of a whole namespace. */
  poll: (namespaceId: string, sourceId?: string) => Promise<void>;
  /** Request one whole-namespace poll per namespace. */
  pollNamespaces: (namespaceIds: string[]) => Promise<void>;
}

// A refusal the server explains: its detail says what went wrong and
// its hint how to recover, as in `useDecision`.
function serverMessage(error: ApiError, fallback: string): PollMessage {
  return { text: errorDetail(error) ?? fallback, hint: errorHint(error) };
}

/**
 * The message for a failed poll request, keyed by the stable code of
 * the API's refusal (the status alone for an unexplained one).
 *
 * :param error: What the request threw.
 * :returns: Text and optional hint to show.
 */
export function pollErrorMessage(error: unknown): PollMessage {
  if (error instanceof ApiError) {
    switch (errorCode(error)) {
      case "permission_required":
        return { text: forbiddenText(error), hint: errorHint(error) };
      case "namespace_not_found":
        return {
          text: "That namespace no longer exists in the configuration " +
            "loaded by the backend; reload this page.",
        };
      case "source_not_found":
        return {
          text: "That registration no longer exists in the configuration " +
            "loaded by the backend; reload this page.",
        };
      case "not_pollable":
        return serverMessage(
          error,
          "This registration cannot be polled right now (disabled or " +
            "push-only).",
        );
      case "config_unavailable":
        return serverMessage(
          error,
          "The catalog configuration is not loaded, so nothing can be " +
            "polled. Ask an administrator to fix it.",
        );
      default:
        if (error.status === 403) {
          return { text: forbiddenText(error) };
        }
    }
  }
  return {
    text: "Could not start the poll. Check your connection and try again.",
  };
}

/**
 * Whether a job has reached an end state, so it is not read again.
 * The one rule for the job lifecycle: the page's "still open" test is
 * its complement.
 *
 * :param job: The job to test.
 * :returns: `true` once the job is done or failed.
 */
export function jobIsSettled(job: PollJob): boolean {
  return job.state === "done" || job.state === "failed";
}

/** What a job follower reports back to its owner. */
interface FollowerHooks {
  /** A fresher state of a followed job was read. */
  store: (job: PollJob) => void;
  /** A read failed; the job is not followed any further. */
  onUnreadable: (job: PollJob) => void;
  /** A runner took a queued job, so a runner is checked in. */
  onStarted: () => Promise<void> | void;
  /** A followed job settled. */
  onSettled: (job: PollJob) => Promise<void> | void;
}

/** Follows jobs with a growing delay, and stops on `dispose`. */
interface JobFollower {
  follow: (first: PollJob) => Promise<void>;
  /** Resolves after a delay, or never once disposed. */
  wait: (delayMs: number) => Promise<void>;
  /** Clear every timer; nothing is read afterwards. */
  dispose: () => void;
}

// Reads a job until it settles, however long that takes. Every wait
// is a timer the follower can clear, so a disposed follower sends no
// request.
function createJobFollower(hooks: FollowerHooks): JobFollower {
  const timers = new Set<ReturnType<typeof setTimeout>>();
  let disposed = false;

  function wait(delayMs: number): Promise<void> {
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        timers.delete(timer);
        resolve();
      }, delayMs);
      timers.add(timer);
    });
  }

  async function follow(first: PollJob): Promise<void> {
    const shownLongEnough = wait(MIN_OPEN_MS);
    let job = first;
    for (let read = 0; !jobIsSettled(job); read += 1) {
      await wait(JOB_POLL_DELAYS_MS[Math.min(read, JOB_POLL_DELAYS_MS.length - 1)]);
      if (disposed) {
        return;
      }
      const wasQueued = job.state === "pending";
      try {
        job = await getPollJob(job.namespace, job.id);
      } catch {
        if (!disposed) hooks.onUnreadable(job);
        return;
      }
      if (jobIsSettled(job)) {
        await shownLongEnough;
      }
      if (disposed) {
        return;
      }
      hooks.store(job);
      if (wasQueued && job.state === "running") {
        await hooks.onStarted();
      }
    }
    await hooks.onSettled(job);
  }

  function dispose(): void {
    disposed = true;
    for (const timer of timers) {
      clearTimeout(timer);
    }
    timers.clear();
  }

  return { follow, wait, dispose };
}

const UNREADABLE_JOB =
  "Could not read the poll's state. It may still run; reload the page " +
  "to see the result.";

/** What a request asks to poll; without a source, the namespace. */
interface PollTarget {
  namespaceId: string;
  sourceId?: string;
}

// The newest job that covers a registration: its own, or one of its
// whole namespace.
function newestJobFor(
  jobs: Record<string, PollJob>,
  namespaceId: string,
  sourceId: string,
): PollJob | null {
  let newest: PollJob | null = null;
  for (const job of Object.values(jobs)) {
    const covers =
      job.namespace === namespaceId &&
      (job.source_id === null || job.source_id === sourceId);
    if (covers && (newest === null || job.requested_at > newest.requested_at)) {
      newest = job;
    }
  }
  return newest;
}

/**
 * Request polls and follow their jobs.
 *
 * :param options: The refresh the caller runs after a request and
 *     after a job settles.
 * :returns: The request functions and the state they drive.
 */
export function usePollJobs({ refresh }: PollJobsOptions): PollJobs {
  const jobs = shallowRef<Record<string, PollJob>>({});
  const error = ref<PollMessage | null>(null);
  const finished = shallowRef<PollJob | null>(null);
  const freshIds = shallowRef<ReadonlySet<string>>(new Set());
  const inFlight = shallowRef<PollTarget[]>([]);

  function store(job: PollJob): void {
    jobs.value = { ...jobs.value, [job.id]: job };
  }

  // Drops the job, or its button would stay busy for good.
  function onUnreadable(job: PollJob): void {
    jobs.value = Object.fromEntries(
      Object.entries(jobs.value).filter(([id]) => id !== job.id),
    );
    error.value = { text: UNREADABLE_JOB };
  }

  // Refreshes first, so the message and the table agree.
  async function onSettled(job: PollJob): Promise<void> {
    await refresh();
    if (job.state === "failed") {
      error.value = {
        text: "The poll failed.",
        hint: job.error ? jobErrorLabel(job.error) : undefined,
      };
    } else {
      finished.value = job;
    }
  }

  const follower = createJobFollower({
    store,
    onStarted: refresh,
    onSettled,
    onUnreadable,
  });
  onScopeDispose(follower.dispose);

  async function keepFresh(id: string): Promise<void> {
    freshIds.value = new Set([...freshIds.value, id]);
    await follower.wait(FRESH_MS);
    freshIds.value = new Set([...freshIds.value].filter((other) => other !== id));
  }

  async function request(namespaceId: string, sourceId?: string): Promise<void> {
    const job = await requestPoll(namespaceId, sourceId);
    store(job);
    void keepFresh(job.id);
    void follower.follow(job);
    await refresh();
  }

  // Clears the last messages and keeps the targets while it runs.
  async function tracked(
    targets: PollTarget[],
    run: () => Promise<void>,
  ): Promise<void> {
    error.value = null;
    finished.value = null;
    inFlight.value = [...inFlight.value, ...targets];
    try {
      await run();
    } finally {
      inFlight.value = inFlight.value.filter((one) => !targets.includes(one));
    }
  }

  const poll = (namespaceId: string, sourceId?: string) =>
    tracked([{ namespaceId, sourceId }], () =>
      request(namespaceId, sourceId).catch((caught) => {
        error.value = pollErrorMessage(caught);
      }),
    );

  const pollNamespaces = (namespaceIds: string[]) =>
    tracked(namespaceIds.map((namespaceId) => ({ namespaceId })), async () => {
      const results = await Promise.allSettled(
        namespaceIds.map((id) => request(id)),
      );
      const failed = results.find((result) => result.status === "rejected");
      if (failed) error.value = pollErrorMessage(failed.reason);
    });

  return {
    requestingAll: computed(() => inFlight.value.some((one) => !one.sourceId)),
    isRequesting: (namespaceId, sourceId) =>
      inFlight.value.some(
        (one) =>
          one.namespaceId === namespaceId &&
          (!one.sourceId || one.sourceId === sourceId),
      ),
    error,
    finished,
    jobFor: (namespaceId, sourceId) =>
      newestJobFor(jobs.value, namespaceId, sourceId),
    isFresh: (job) => job !== null && freshIds.value.has(job.id),
    poll,
    pollNamespaces,
  };
}
