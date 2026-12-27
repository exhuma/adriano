/**
 * Propose the short name of a space for its name.
 *
 * The server decides whether a short name is valid; this only saves
 * typing.
 *
 * :param name: For example "Équipe Plate-forme (EU)".
 * :returns: For example "equipe-plate-forme-eu".
 */
export function shortNameOf(name: string): string {
  return name
    .normalize("NFKD")
    .replace(/\p{Mark}/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, 63)
    .replace(/^-+|-+$/g, "");
}
