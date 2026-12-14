<script setup lang="ts">
/**
 * Append-only decision history of one ADR: action,
 * reviewer, timestamp, comment, digest, and provenance for every
 * accept/reject event, oldest first (as the API returns it). The
 * action wording switches to "Verified" for an accepted erratum
 * (RFC report/verify/reject vocabulary) when `recordKind` is
 * "erratum"; the underlying action stays accepted/rejected either
 * way. At the published level (`redacted`) the reviewer, comment
 * and provenance columns are left out -- the API sends them as
 * `null` -- and one line says who sees them; a signed-out visitor
 * gets a Sign in button there.
 */
import SignInButtons from "@/components/SignInButtons.vue";
import type { DecisionSummaryOut } from "@/types/approval";
import type { RecordKind } from "@/types/records";
import { formatDateTime, formatRelativeTime } from "@/utils/dates";
import { decisionActionLabel } from "@/utils/labels";
import { shortDigest } from "@/utils/digest";

const props = defineProps<{
  /** Every decision event of the ADR, oldest first. */
  history: DecisionSummaryOut[];
  /** Whether the viewed record is a normal decision or an erratum;
   *  picks the "Accepted" vs "Verified" wording for the accepted
   *  action (RFC report/verify/reject vocabulary). Defaults to
   *  "decision" for callers that have not yet opted in. */
  recordKind?: RecordKind;
  /** Whether the caller sees the published level only: no reviewer,
   *  comment or provenance (`ApprovalOut.redacted`). */
  redacted?: boolean;
}>();

function provenanceText(event: DecisionSummaryOut): string {
  if (event.provenance === null) {
    return "—";
  }
  const kind = event.provenance.kind === "candidate" ? "Candidate" : "Published";
  const ref = event.provenance.ref;
  return ref ? `${kind} @ ${ref}` : kind;
}
</script>

<template>
  <v-table v-if="history.length > 0" density="compact" class="history-table">
    <caption class="d-sr-only">Decision history, oldest first</caption>
    <thead>
      <tr>
        <th scope="col">Action</th>
        <th v-if="!redacted" scope="col">Reviewer</th>
        <th scope="col">When</th>
        <th v-if="!redacted" scope="col">Comment</th>
        <th scope="col">Content</th>
        <th v-if="!redacted" scope="col">Provenance</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="event in history" :key="event.id">
        <td>
          <v-icon
            :icon="decisionActionLabel(event.action, props.recordKind).icon"
            :color="decisionActionLabel(event.action, props.recordKind).color"
            size="small"
            aria-hidden="true"
          />
          {{ decisionActionLabel(event.action, props.recordKind).text }}
        </td>
        <td v-if="!redacted">
          <span :title="`${event.actor_issuer}|${event.actor_subject}`">
            {{ event.actor_display ?? event.actor_subject ?? "—" }}
          </span>
        </td>
        <td>
          <span :title="formatDateTime(event.created_at) ?? undefined">
            {{ formatRelativeTime(event.created_at) }}
          </span>
        </td>
        <td v-if="!redacted">{{ event.comment ?? "—" }}</td>
        <td>
          <code :title="event.digest">{{ shortDigest(event.digest) }}</code>
          <span v-if="event.current_digest" class="text-body-small text-medium-emphasis ml-1">
            (current content)
          </span>
          <span v-else class="text-body-small text-medium-emphasis ml-1">
            (earlier revision)
          </span>
        </td>
        <td v-if="!redacted">{{ provenanceText(event) }}</td>
      </tr>
    </tbody>
  </v-table>
  <p v-else class="text-body-medium text-medium-emphasis">
    No formal decisions recorded yet.
  </p>
  <div
    v-if="redacted && history.length > 0"
    class="d-flex flex-wrap align-center ga-2 mt-2"
  >
    <p class="text-body-medium text-medium-emphasis">
      Reviewer names and comments are shown to readers of the namespace.
    </p>
    <SignInButtons variant="text" />
  </div>
</template>

<style scoped>
/* Vuetify's own `text-wrap` utility class would have to repeat on
   every one of this table's 12 header/data cells (no table-level prop
   sets it); this free-text comment/provenance table must never clip,
   so one scoped rule covers every cell instead. */
.history-table :deep(td),
.history-table :deep(th) {
  white-space: normal;
}
</style>
