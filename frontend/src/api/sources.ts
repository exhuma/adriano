/**
 * Typed calls to the source registration status, poll-job and
 * ingest-runner API.
 */
import { api } from "@/api";
import type { SpaceRunner, PollJob, SourceOut } from "@/types/sources";

export type { SpaceRunner, PollJob, SourceOut };

/**
 * List every stored source registration with its freshness.
 *
 * :returns: One entry per registration, ordered by id.
 */
export function listSources(): Promise<SourceOut[]> {
  return api.get<SourceOut[]>("/api/v1/sources");
}

/** The poll button is busy until these requests end, so they must. */
const POLL_TIMEOUT_MS = 30_000;

/**
 * Request a poll job of a space's ingest runner. Requires the
 * `operate` permission on the space.
 *
 * :param space: Space id.
 * :param sourceId: The registration to poll; omitted: every
 *     registration of the space.
 * :returns: The pending job (HTTP 202); a pending job that already
 *     covers the request is returned instead of a new one.
 * :throws ApiError: `403` without `operate`; `404` for an unknown
 *     space or registration; `409` if nothing is pollable; `503`
 *     while the catalog file is not loaded.
 */
export function requestPoll(
  space: string,
  sourceId?: string,
): Promise<PollJob> {
  return api.post<PollJob>(
    `/api/v1/spaces/${encodeURIComponent(space)}/sources/jobs`,
    { source_id: sourceId ?? null },
    { timeoutMs: POLL_TIMEOUT_MS },
  );
}

/**
 * Read a poll job.
 *
 * :param space: Space id of the job.
 * :param jobId: Job id.
 * :returns: The job with its state, outcome and error.
 * :throws ApiError: `404` for an unknown or hidden job.
 */
export function getPollJob(space: string, jobId: string): Promise<PollJob> {
  return api.get<PollJob>(
    `/api/v1/spaces/${encodeURIComponent(space)}/sources/jobs/` +
      encodeURIComponent(jobId),
    { timeoutMs: POLL_TIMEOUT_MS },
  );
}

/**
 * Describe the ingest runner and newest jobs of each space the
 * caller can read or operate.
 *
 * :returns: One entry per such space.
 */
export function listRunners(): Promise<SpaceRunner[]> {
  return api.get<SpaceRunner[]>("/api/v1/sources/runners");
}
