/**
 * View data for the Sources page: one display-ready row per
 * registration, derived once so the template never re-derives them
 * (and never has to narrow the recursive `JsonValue` type of
 * `last_error` itself).
 */
import { computed, type ComputedRef, type Ref } from "vue";

import { useAuth } from "@/composables/useAuth";
import type { SourceOut } from "@/types/sources";
import { formatDateTime, formatRelativeTime } from "@/utils/dates";
import {
  pollStatusLabel,
  recoveryHint,
  staleStatusText,
  type StatusLabel,
} from "@/utils/labels";
import { describeLastError, type SourceProblemDisplay } from "@/utils/sourceErrors";

/** Pre-resolved view data for one registration row. */
export interface SourceRow {
  id: string;
  /** Title of the registration's namespace. */
  namespace: string;
  /** Id of the registration's namespace, for the poll routes. */
  namespaceId: string;
  /** Whether the caller operates this registration's namespace. */
  canOperate: boolean;
  type: string;
  intake: string;
  publishedRef: string;
  enabled: boolean;
  pollable: boolean;
  statusLabel: StatusLabel;
  /** Secondary staleness note shown next to the status chip, or
   *  `null` -- never a second chip. */
  staleText: string | null;
  lastAttempt: { relative: string; absolute: string } | null;
  lastSuccess: { relative: string; absolute: string } | null;
  /** Documents of this registration intake could not index. */
  notIndexedCount: number;
  problem: SourceProblemDisplay;
  hint: string | null;
  /** Whether this row has problem/recovery detail to show as a
   *  full-width sub-row: the detail itself for an operator, a neutral
   *  note that it is withheld for everyone else. */
  hasProblemDetail: boolean;
}

/** How to display a registration's problem, readably -- never the
 *  raw `last_error` JSON (audit finding S3). */
function problemDisplay(source: SourceOut): SourceProblemDisplay {
  if (source.config_error) {
    return {
      kind: "config",
      code: source.config_error_code,
      text: source.config_error,
    };
  }
  return describeLastError(source.last_error);
}

/** A concrete next step for the operator, or `null` when healthy.
 *  Tailored per problem code (`recoveryHint` in `utils/labels/sources
 *  .ts`), not a single per-source-type sentence: that generic text
 *  used to recommend checking a token env var even for e.g.
 *  `removed_from_config`, which has no catalog.yaml entry left to
 *  check at all (Batch B follow-up to Task 8/R-10). */
function nextStep(
  source: SourceOut,
  problem: SourceProblemDisplay,
): string | null {
  const hasProblem = problem.kind !== "none";
  if (!hasProblem && source.last_status !== "failed" && source.last_status !== "partial") {
    return null;
  }
  return recoveryHint(problem, source.type);
}

/** Resolve the display-ready fields for one registration row once,
 *  so the template never re-derives them (and never has to narrow
 *  the recursive `JsonValue` type of `last_error` itself). */
function toRow(
  source: SourceOut,
  { can, namespaceTitle }: Pick<ReturnType<typeof useAuth>, "can" | "namespaceTitle">,
): SourceRow {
  const canOperate = can("operate", source.namespace);
  const problem = problemDisplay(source);
  const hint = nextStep(source, problem);
  return {
    id: source.id,
    namespace: namespaceTitle(source.namespace),
    namespaceId: source.namespace,
    canOperate,
    type: source.type,
    intake: source.intake.join(", "),
    publishedRef: source.published_ref,
    enabled: source.enabled,
    pollable: source.enabled && source.intake.includes("poll"),
    statusLabel: pollStatusLabel(source.last_status, source.stale),
    staleText: staleStatusText(source.last_status, source.stale),
    lastAttempt: source.last_attempt_at
      ? {
          relative: formatRelativeTime(source.last_attempt_at) ?? "",
          absolute: formatDateTime(source.last_attempt_at) ?? "",
        }
      : null,
    lastSuccess: source.last_success_at
      ? {
          relative: formatRelativeTime(source.last_success_at) ?? "",
          absolute: formatDateTime(source.last_success_at) ?? "",
        }
      : null,
    notIndexedCount: source.not_indexed_count,
    problem,
    hint,
    // The backend withholds `config_error` and `last_error` from callers
    // who do not operate the namespace. The status it still serves
    // (a failed or partial poll, a disabled registration) tells them
    // there is something they cannot see, so say that instead of
    // showing nothing, which would read as "healthy".
    hasProblemDetail: canOperate
      ? problem.kind !== "none" || hint !== null
      : source.last_status === "failed" ||
        source.last_status === "partial" ||
        !source.enabled,
  };
}


/**
 * Display rows for *sources*, recomputed when the sources or the
 * caller's permissions change.
 *
 * :param sources: The loaded registrations (a `shallowRef`: see
 *     `SourcesView` for why).
 * :returns: ``{rows}``, one `SourceRow` per registration.
 */
export function useSourceRows(sources: Ref<SourceOut[]>): {
  rows: ComputedRef<SourceRow[]>;
} {
  const auth = useAuth();
  const rows = computed(() => sources.value.map((source) => toRow(source, auth)));
  return { rows };
}
