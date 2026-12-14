/**
 * Typed calls to the source registration status, poll-job and
 * ingest-runner API.
 */
import { api } from "@/api";
import type { NamespaceRunner, PollJob, SourceOut } from "@/types/sources";

export type { NamespaceRunner, PollJob, SourceOut };

/** Response of the removed poll routes; goes with their callers. */
export interface PollAcceptedOut {
  accepted: string[];
  message: string;
}

/**
 * List every stored source registration with its freshness.
 *
 * :returns: One entry per registration, ordered by id.
 */
export function listSources(): Promise<SourceOut[]> {
  return api.get<SourceOut[]>("/api/v1/sources");
}

/**
 * Request a poll job of a namespace's ingest runner. Requires the
 * `operate` permission on the namespace.
 *
 * :param namespace: Namespace id.
 * :param sourceId: The registration to poll; omitted: every
 *     registration of the namespace.
 * :returns: The pending job (HTTP 202); a pending job that already
 *     covers the request is returned instead of a new one.
 * :throws ApiError: `403` without `operate`; `404` for an unknown
 *     namespace or registration; `409` if nothing is pollable; `503`
 *     while the catalog file is not loaded.
 */
export function requestPoll(
  namespace: string,
  sourceId?: string,
): Promise<PollJob> {
  return api.post<PollJob>(
    `/api/v1/ns/${encodeURIComponent(namespace)}/sources/jobs`,
    { source_id: sourceId ?? null },
  );
}

/**
 * Read a poll job.
 *
 * :param namespace: Namespace id of the job.
 * :param jobId: Job id.
 * :returns: The job with its state, outcome and error.
 * :throws ApiError: `404` for an unknown or hidden job.
 */
export function getPollJob(namespace: string, jobId: string): Promise<PollJob> {
  return api.get<PollJob>(
    `/api/v1/ns/${encodeURIComponent(namespace)}/sources/jobs/` +
      encodeURIComponent(jobId),
  );
}

/**
 * Describe the ingest runner and newest jobs of each namespace the
 * caller can read or operate.
 *
 * :returns: One entry per such namespace.
 */
export function listRunners(): Promise<NamespaceRunner[]> {
  return api.get<NamespaceRunner[]>("/api/v1/sources/runners");
}

/** Removed route; goes with `SourcesView`'s switch to poll jobs. */
export function pollAllSources(): Promise<PollAcceptedOut> {
  return api.post<PollAcceptedOut>("/api/v1/sources/poll");
}

/** Removed route; goes with `SourcesView`'s switch to poll jobs. */
export function pollSource(id: string): Promise<PollAcceptedOut> {
  return api.post<PollAcceptedOut>(
    `/api/v1/sources/${encodeURIComponent(id)}/poll`,
  );
}
