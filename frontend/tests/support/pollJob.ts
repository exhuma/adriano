/** Shared factories for poll jobs and the runner view of a namespace. */
import type { NamespaceRunner, PollJob, RunnerState } from "@/types/sources";

/**
 * A poll job; override any field.
 *
 * :param overrides: Fields to replace on the default pending job.
 * :returns: The job.
 */
export function pollJob(overrides: Partial<PollJob> = {}): PollJob {
  return {
    id: "job-1",
    namespace: "platform",
    source_id: null,
    trigger: "api",
    state: "pending",
    requested_at: "2026-01-01T00:00:00Z",
    started_at: null,
    finished_at: null,
    requested_by_display: "Alice",
    outcome: [],
    error: null,
    runner: "ok",
    ...overrides,
  };
}

/**
 * A namespace's runner entry for the given state.
 *
 * :param state: The runner's state; `none` has no runner record.
 * :param jobs: The namespace's recent jobs.
 * :param overrides: Fields to replace on the entry.
 * :returns: The entry.
 */
export function namespaceRunner(
  state: RunnerState,
  jobs: PollJob[] = [],
  overrides: Partial<NamespaceRunner> = {},
): NamespaceRunner {
  return {
    namespace: "payments",
    expected: true,
    state,
    runner:
      state === "none"
        ? null
        : {
            started_at: "2026-01-01T00:00:00Z",
            heartbeat_at: "2026-01-01T00:10:00Z",
            stopped_at: state === "stopped" ? "2026-01-01T00:11:00Z" : null,
            poll_interval_minutes: 15,
            next_poll_at: "2026-01-01T00:25:00Z",
            activity: "idle",
          },
    jobs,
    ...overrides,
  };
}
