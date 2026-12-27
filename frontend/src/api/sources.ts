/**
 * API calls for the sources of the spaces the caller reads.
 */
import { api } from "@/api";
import type { SourceOut } from "@/types/sources";

/**
 * List the sources of every space the caller reads.
 *
 * :returns: The sources by space, each space in its own order.
 */
export function listSources(): Promise<SourceOut[]> {
  return api.get<SourceOut[]>("/api/v1/sources");
}

/**
 * Ask for a sync; the next runner that can read the source does it.
 *
 * :param source: The source, in a space the caller manages.
 */
export async function syncSource(
  source: Pick<SourceOut, "space" | "id">,
): Promise<void> {
  await api.post(
    `/api/v1/spaces/${encodeURIComponent(source.space)}/sources/` +
      `${encodeURIComponent(source.id)}/sync`,
  );
}
