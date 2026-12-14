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

/** Delays between two reads of a job; the last one repeats. */
export const JOB_POLL_DELAYS_MS = [1000, 2000, 4000, 8000, 15000];

/** Reads of one job before it is left alone (it keeps its last
 *  state; a job nobody runs stays queued indefinitely). */
export const MAX_JOB_READS = 40;

/** A refusal as the page shows it: what happened and, when the
 *  server explains it, how to recover. */
export interface PollMessage {
  text: string;
  /** The server's remedy (`hint`), shown on its own line. */
  hint?: string;
}

/** What the composable needs from its caller. */
export interface PollJobsOptions {
  /** Called once a job is queued (a runner list may have changed)
   *  and once more when a followed job settles (the sources have). */
  refresh: () => Promise<void> | void;
}

/** What `usePollJobs` returns. */
export interface PollJobs {
  /** Jobs requested in this page visit, by id, with their last
   *  known state. */
  jobs: Ref<Record<string, PollJob>>;
  /** Whether a request is on its way. */
  requesting: ComputedRef<boolean>;
  /** The latest refusal, or `null`. */
  error: Ref<PollMessage | null>;
  /** The newest job of this visit that covers a registration. */
  jobFor: (namespaceId: string, sourceId: string) => PollJob | null;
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

function isSettled(job: PollJob): boolean {
  return job.state === "done" || job.state === "failed";
}

/**
 * Request polls and follow their jobs.
 *
 * :param options: The refresh the caller runs after a request and
 *     after a job settles.
 * :returns: The tracked jobs and the request functions.
 */
export function usePollJobs({ refresh }: PollJobsOptions): PollJobs {
  const jobs = shallowRef<Record<string, PollJob>>({});
  const error = ref<PollMessage | null>(null);
  const inFlight = ref(0);
  const timers = new Set<ReturnType<typeof setTimeout>>();
  let disposed = false;

  onScopeDispose(() => {
    disposed = true;
    for (const timer of timers) {
      clearTimeout(timer);
    }
    timers.clear();
  });

  function store(job: PollJob): void {
    jobs.value = { ...jobs.value, [job.id]: job };
  }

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
    let job = first;
    for (let read = 0; read < MAX_JOB_READS && !isSettled(job); read += 1) {
      await wait(JOB_POLL_DELAYS_MS[Math.min(read, JOB_POLL_DELAYS_MS.length - 1)]);
      if (disposed) {
        return;
      }
      try {
        job = await getPollJob(job.namespace, job.id);
      } catch {
        error.value = {
          text: "Could not read the poll's state. Reload the page to see " +
            "the result.",
        };
        return;
      }
      if (disposed) {
        return;
      }
      store(job);
    }
    if (isSettled(job)) {
      await refresh();
    }
  }

  async function request(namespaceId: string, sourceId?: string): Promise<void> {
    const job = await requestPoll(namespaceId, sourceId);
    store(job);
    await refresh();
    void follow(job);
  }

  async function poll(namespaceId: string, sourceId?: string): Promise<void> {
    error.value = null;
    inFlight.value += 1;
    try {
      await request(namespaceId, sourceId);
    } catch (caught) {
      error.value = pollErrorMessage(caught);
    } finally {
      inFlight.value -= 1;
    }
  }

  async function pollNamespaces(namespaceIds: string[]): Promise<void> {
    error.value = null;
    inFlight.value += 1;
    try {
      const results = await Promise.allSettled(
        namespaceIds.map((id) => request(id)),
      );
      const failed = results.find((result) => result.status === "rejected");
      if (failed) {
        error.value = pollErrorMessage(failed.reason);
      }
    } finally {
      inFlight.value -= 1;
    }
  }

  function jobFor(namespaceId: string, sourceId: string): PollJob | null {
    let newest: PollJob | null = null;
    for (const job of Object.values(jobs.value)) {
      const covers =
        job.namespace === namespaceId &&
        (job.source_id === null || job.source_id === sourceId);
      if (covers && (newest === null || job.requested_at > newest.requested_at)) {
        newest = job;
      }
    }
    return newest;
  }

  return {
    jobs,
    requesting: computed(() => inFlight.value > 0),
    error,
    jobFor,
    poll,
    pollNamespaces,
  };
}
