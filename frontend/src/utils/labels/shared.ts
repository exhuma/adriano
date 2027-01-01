/**
 * Types and constants shared across the `utils/labels/*` modules
 * (approval, records, errata, search, sources, issues).
 * Re-exported through `index.ts`, the public `@/utils/labels` entry point.
 */

/** An icon + text + colour triple rendered as a `StatusChip`. */
export interface StatusLabel {
  /** Material Design Icons name. */
  icon: string;
  /** Visible label text. */
  text: string;
  /** Vuetify theme colour token, or `undefined` for a neutral chip. */
  color?: string;
  /**
   * Full meaning announced to assistive tech when `text` has been
   * shortened for space (`StatusChip`'s `ariaLabel` prop); falls
   * back to `text` when omitted, so it stays optional here.
   */
  ariaLabel?: string;
}

/**
 * Neutral status for content that cannot be decided at all because
 * of a content problem, e.g. a missing/invalid `uuid` or
 * invalid encoding (`ApprovalOut.approvable === false`). The icon is
 * error-ish (an alert glyph) but the chip carries no colour: text
 * and icon carry the meaning, not an error-red fill
 * (a neutral chip with an error-ish icon, never the error colour as
 * the only signal). Shared by
 * `approval.ts` and `search.ts`, which both apply this override.
 */
export const BLOCKED_STATUS_LABEL: StatusLabel = {
  icon: "mdi-alert-circle-outline",
  text: "Blocked",
  ariaLabel: "Blocked — this content cannot be decided",
};

/** Explanation sentence paired with {@link BLOCKED_STATUS_LABEL},
 *  shared by `approval.ts`'s `approvalStateExplanation` (the main
 *  column's explanation paragraph) and `decideBlockedLabel` (the
 *  blocked-reason line), so both read identically. */
export const BLOCKED_EXPLANATION =
  "This content can't be decided until its problems are fixed.";

/**
 * Neutral status for a draft (`draft: true` in its header): nobody can
 * decide it yet, whatever else holds. It wins over
 * {@link BLOCKED_STATUS_LABEL}, as the draft state wins over every
 * other approval state on the backend. Shared by `approval.ts`,
 * `errata.ts` and `search.ts`, so a draft reads the same everywhere.
 */
export const DRAFT_STATUS_LABEL: StatusLabel = {
  icon: "mdi-file-document-edit-outline",
  text: "Draft",
  ariaLabel: "Draft — cannot be decided until the draft flag is removed",
};

/** The chip on a link that a draft makes: the link is listed, but it
 *  changes nothing until the draft flag is removed. */
export const DRAFT_LINK_LABEL: StatusLabel = {
  icon: "mdi-file-document-edit-outline",
  text: "Draft — no effect yet",
};

/** The chip on a link between two spaces: only the people of a space
 *  decide what still holds there. */
export const OTHER_SPACE_LINK_LABEL: StatusLabel = {
  icon: "mdi-information-outline",
  text: "Other space — status unchanged",
};
