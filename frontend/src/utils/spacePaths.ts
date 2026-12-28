/** Router paths of the pages of a space. */

/** The tabs of a space besides its overview. */
export type SpaceSection = "people" | "sources" | "runners";

/**
 * Path of the page of a space.
 *
 * :param space: Short name of the space.
 * :param section: The tab to open; the overview without one.
 * :returns: The router path.
 */
export function spacePath(space: string, section?: SpaceSection): string {
  const base = `/spaces/${encodeURIComponent(space)}`;
  return section ? `${base}/${section}` : base;
}

/** Path of the page with the push tokens of a source. */
export function pushTokensPath(space: string, sourceId: string): string {
  return `${spacePath(space, "sources")}/${encodeURIComponent(sourceId)}/push-tokens`;
}
