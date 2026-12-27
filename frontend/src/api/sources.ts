/**
 * API calls for sources: the overview of every space the caller reads,
 * and what the managers of a space do with its sources and their push
 * tokens.
 */
import { api } from "@/api";
import { spaceUrl } from "@/api/spaces";
import type {
  ManagedSourceOut,
  NewPushTokenOut,
  PushTokenOut,
  SourceChangeIn,
  SourceIn,
  SourceOut,
} from "@/types/sources";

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
  await api.post(spaceUrl(source.space, "sources", source.id, "sync"));
}

/** List the sources of a space with their settings, for its managers. */
export function listSpaceSources(space: string): Promise<ManagedSourceOut[]> {
  return api.get(spaceUrl(space, "sources"));
}

/** Add a source after the others; its first sync is queued. */
export function addSource(
  space: string,
  body: SourceIn,
): Promise<ManagedSourceOut> {
  return api.post(spaceUrl(space, "sources"), body);
}

/** Change a source; a sync is queued. */
export function changeSource(
  space: string,
  id: string,
  body: SourceChangeIn,
): Promise<ManagedSourceOut> {
  return api.put(spaceUrl(space, "sources", id), body);
}

/** Remove a source with its records; verdicts stay. */
export function removeSource(space: string, id: string): Promise<void> {
  return api.delete(spaceUrl(space, "sources", id));
}

/** Put the sources of a space in this order, naming each of them. */
export function reorderSources(space: string, order: string[]): Promise<void> {
  return api.put(spaceUrl(space, "sources", "order"), { order });
}

/** List the push tokens of a source, without their values. */
export function listPushTokens(
  space: string,
  source: string,
): Promise<PushTokenOut[]> {
  return api.get(spaceUrl(space, "sources", source, "push-tokens"));
}

/** Create a push token; the answer is the only one with its value. */
export function createPushToken(
  space: string,
  source: string,
  name: string,
): Promise<NewPushTokenOut> {
  return api.post(spaceUrl(space, "sources", source, "push-tokens"), { name });
}

/** Delete a push token; it stops working at once. */
export function deletePushToken(
  space: string,
  source: string,
  id: string,
): Promise<void> {
  return api.delete(spaceUrl(space, "sources", source, "push-tokens", id));
}
