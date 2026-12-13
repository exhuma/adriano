/**
 * Router paths of the record pages. An ADR is addressed by its
 * namespace and UUID (`/ns/:ns/records/:uuid`); a candidate row adds
 * the ref it was read from (`/ns/:ns/records/:uuid/candidates/:ref`). A ref is a git ref and may
 * contain slashes, so it is kept as a path remainder, each segment
 * encoded.
 */
import type { RecordState } from "@/types/records";

/** Path prefix shared by every page of one ADR. */
export function recordBase(namespace: string, adrUuid: string): string {
  return `/ns/${encodeURIComponent(namespace)}/records/${encodeURIComponent(adrUuid)}`;
}

/** Encode a ref for a URL path: segments encoded, slashes kept. */
export function encodeRefPath(ref: string): string {
  return ref.split("/").map(encodeURIComponent).join("/");
}

/**
 * Path of the page of one ADR's candidate row.
 *
 * :param namespace: The ADR's namespace id.
 * :param adrUuid: The ADR's UUID.
 * :param ref: The ref the candidate was read from (slashes allowed).
 * :returns: The router path.
 */
export function candidatePath(
  namespace: string,
  adrUuid: string,
  ref: string,
): string {
  return `${recordBase(namespace, adrUuid)}/candidates/${encodeRefPath(ref)}`;
}

/**
 * Path of the page of an ADR, or of one of its rows.
 *
 * :param namespace: The ADR's namespace id.
 * :param adrUuid: The ADR's UUID.
 * :param row: The row to open: a candidate opens its own page; a
 *     published row, or no row, opens the ADR page (which shows the
 *     published row, else the newest candidate).
 * :returns: The router path.
 */
export function recordPath(
  namespace: string,
  adrUuid: string,
  row?: { kind: RecordState; ref: string },
): string {
  if (row?.kind === "candidate") {
    return candidatePath(namespace, adrUuid, row.ref);
  }
  return recordBase(namespace, adrUuid);
}
