/**
 * API calls for runners: those of a space, and the shared ones, which
 * the admins of the instance manage.
 */
import { api } from "@/api";
import { spaceUrl } from "@/api/spaces";
import type { NewRunnerOut, RunnerOut } from "@/types/sources";

/** Address of the runners of *space*, or of the shared ones. */
function runnersUrl(space: string | null): string {
  return space === null ? "/api/v1/runners" : spaceUrl(space, "runners");
}

/**
 * List the runners that may work for a space, or the shared ones.
 *
 * :param space: Short name of the space, `null` for the shared ones.
 * :returns: The runners by name.
 */
export function listRunners(space: string | null): Promise<RunnerOut[]> {
  return api.get(runnersUrl(space));
}

/** Create a runner; the answer is the only one with its token. */
export function createRunner(
  space: string | null,
  name: string,
): Promise<NewRunnerOut> {
  return api.post(runnersUrl(space), { name });
}

/** Delete a runner; its token stops working at once. */
export function deleteRunner(space: string | null, id: string): Promise<void> {
  return api.delete(`${runnersUrl(space)}/${encodeURIComponent(id)}`);
}
