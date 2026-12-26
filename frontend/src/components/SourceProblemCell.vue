<script setup lang="ts">
/**
 * One Sources-table cell: a registration's problem (readable text or
 * a list, never raw JSON -- audit finding S3) plus its recovery
 * hint. Rendered by `SourcesView.vue` inside a full-width sub-row
 * under a failing registration, not a dedicated table column
 * (a far-right "Problem & recovery" column was
 * the one most likely to be scrolled out of view, and the operator
 * needs it most). Extracted to keep that view within the
 * component-size target.
 *
 * Each `list`-kind item's stable `code`, when recognised, is shown
 * as a plain-language headline with the
 * backend's own message kept underneath as secondary "Details" text
 * -- never discarded, since it carries the per-instance specifics
 * (which project, which file). A `config`-kind problem (a
 * registration's `config_error`) is labelled the same way from its
 * stable `config_error_code`. A `text`-kind problem (no code at all)
 * gets a generic "Problem" headline instead.
 *
 * Operator-only detail (env-var names, recovery steps) is gated by
 * `canOperate`, the caller's `operate` grant on the registration's
 * namespace: the backend withholds `config_error` and `last_error`
 * from everyone else, so a reader sees only the Status/Last-attempt/
 * Last-success columns elsewhere in the row. This cell then shows a
 * neutral note that the details are withheld when the status says
 * there is something to see (`detailsWithheld`), and the dash
 * fallback otherwise -- never text that could be read as "healthy".
 */
import type { SourceProblemDisplay } from "@/utils/sourceErrors";
import { configErrorLabel, pollProblemLabel } from "@/utils/labels";

defineProps<{
  /** How to render the registration's problem, if any. */
  problem: SourceProblemDisplay;
  /** A concrete next step for the operator, or `null` when healthy. */
  hint: string | null;
  /** Whether the caller has the `operate` permission; `false` hides
   *  this cell's content entirely (decision 3: readers see status
   *  and dates only). */
  canOperate: boolean;
  /** For a caller who cannot operate the namespace: whether the row's
   *  status (failed, partial, disabled) says there is a problem whose
   *  details were withheld. */
  detailsWithheld?: boolean;
}>();
</script>

<template>
  <template v-if="canOperate && (problem.kind !== 'none' || hint)">
    <p v-if="problem.kind === 'text'" class="text-body-medium">
      <span class="text-label-large d-block">Problem</span>
      {{ problem.text }}
    </p>
    <p v-else-if="problem.kind === 'config'" class="text-body-medium">
      <span class="text-label-large d-block">Configuration problem</span>
      {{ configErrorLabel(problem.code) ?? problem.text }}
      <span
        v-if="configErrorLabel(problem.code)"
        class="text-body-small text-medium-emphasis d-block"
      >
        Details: {{ problem.text }}
      </span>
    </p>
    <ul v-else-if="problem.kind === 'list'" class="ma-0 ps-4">
      <li v-for="(item, index) in problem.items" :key="index" class="text-body-medium">
        {{ pollProblemLabel(item.code) ?? item.message }}
        <span
          v-if="pollProblemLabel(item.code)"
          class="text-body-small text-medium-emphasis d-block"
        >
          Details: {{ item.message }}
        </span>
      </li>
    </ul>
    <p v-if="hint" class="text-body-medium text-medium-emphasis">
      {{ hint }}
    </p>
  </template>
  <span v-else-if="!canOperate && detailsWithheld" class="text-medium-emphasis">
    Problem details are shown to operators of this namespace.
  </span>
  <span v-else class="text-medium-emphasis">—</span>
</template>

