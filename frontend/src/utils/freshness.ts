/**
 * Pure wording helpers for the record page's provenance and
 * freshness/stale banner. Kept separate from `labels.ts` (icon/text
 * chips) because these return full sentences whose wording depends
 * on the record kind and the latest sync, not just an enum value.
 */
import type { FreshnessOut, ProvenanceOut, RecordState } from "@/types/records";
import { formatDateTime } from "@/utils/dates";

/**
 * Describe where a record's content came from, worded for the
 * record's kind.
 *
 * :param kind: Published or candidate.
 * :param provenance: Source/project/ref and last-content-change time.
 * :returns: One sentence, never mentioning a sync for a candidate.
 */
export function provenanceText(kind: RecordState, provenance: ProvenanceOut): string {
  if (kind === "candidate") {
    const at = formatDateTime(provenance.updated_at) ?? "an unknown time";
    return `Submitted from ref ${provenance.ref} at ${at} ` +
      `(${provenance.source} / ${provenance.project}).`;
  }
  return `Published from ${provenance.source} / ${provenance.project}.`;
}

/**
 * Warn that a published record may be older than its file, if so.
 *
 * :param kind: Published or candidate. A candidate was pushed, so no
 *     sync brings it up to date.
 * :param provenance: Where the record comes from.
 * :param freshness: How its source is doing.
 * :returns: The text, or `null` when there is nothing to warn about.
 */
export function freshnessBannerText(
  kind: RecordState,
  provenance: ProvenanceOut,
  freshness: FreshnessOut,
): string | null {
  if (kind === "candidate" || !freshness.stale) {
    return null;
  }
  const success = formatDateTime(freshness.last_success_at);
  if (!success) {
    return `The source ${provenance.source} was never synced successfully; ` +
      "this record may not be the current revision.";
  }
  if (freshness.last_status === "failed") {
    const at = formatDateTime(freshness.last_attempt_at) ?? "an unknown time";
    return `The last sync of ${provenance.source} failed at ${at}; this ` +
      `is the revision of ${success} and may not be the current one.`;
  }
  return `The source ${provenance.source} was last synced ${success}; it ` +
    "may have changed since.";
}
