<script setup lang="ts">
/**
 * Record detail page header: title, state/kind/issue chips, the
 * provenance sentence distinguishing candidate from published (with
 * an inline errata link), and the accepted-
 * candidate note. Purely presentational: all labels are computed by
 * the parent view from the loaded record. Obsoleted/updated status
 * lives in the single lifecycle notice in `RecordStatusBanners`
 * below this header (rfc-editor.org/info layout), not here. Chips
 * are shown exactly as given: the caller only passes a non-`null`
 * `recordKindLabel`/`recordTypeLabel` for a non-default state --
 * "Published" and "Decision" add nothing: published is the default
 * lifecycle state, and the kind already shows in the sidebar).
 * the "View errata" anchor had no colour class,
 * so the browser's own link colour rendered instead of the theme
 * (4.14:1 in dark -- below 4.5:1). `text-primary` (Vuetify's own
 * theme-colour utility) fixes both the unvisited and the browser's
 * `:visited` colour, since any author rule -- with or without a
 * `:visited` selector -- outranks the user-agent stylesheet's
 * default link colours in both states.
 */
import StatusChip from "@/components/StatusChip.vue";
import type { RecordKind } from "@/types/records";
import type { StatusLabel } from "@/utils/labels";
import { spacePath } from "@/utils/spacePaths";

defineProps<{
  /** Short name of the record's space, whose page the chip opens. */
  space: string;
  /** Title of the record's space (its id when the caller's
   *  identity does not name it), shown as a chip. */
  spaceName: string;
  /** Record title, shown as the page's `h1`. For a resolved erratum
   *  this is "Erratum for <target title>", computed by the caller
   *  (`useRecordDetailView`), not the erratum's own stored title. */
  title: string;
  /** Subtitle line under the `h1`, e.g. the erratum's section, or
   *  `null` to hide it. */
  subtitle?: string | null;
  /** Whether the viewed record is a normal decision or an erratum;
   *  picks the accepted-candidate note's wording. */
  recordKind: RecordKind;
  /** Candidate chip, or `null` to hide it (published is the default
   *  lifecycle state, never shown as a chip). */
  recordKindLabel: StatusLabel | null;
  /** Erratum chip, or `null` to hide it (decision is the default
   *  record kind, already shown in the sidebar's Metadata card, so
   *  it is never shown as a chip). */
  recordTypeLabel: StatusLabel | null;
  /** Validation issue-count chip, or `null` when there are none. */
  issueIndicator: StatusLabel | null;
  /** Sentence distinguishing candidate (with branch) from published. */
  provenanceSentence: string;
  /** "N erratum(s)"/"N proposed errata" link text appended to the
   *  metadata line as "… · <text> · View errata", or `null`/omitted
   *  to hide it when the decision has no errata at all. */
  errataLinkText?: string | null;
  /** Whether to show the accepted-candidate note (works for both a
   *  decision and an erratum; this component picks the wording). */
  showAcceptedCandidateNote: boolean;
}>();
</script>

<template>
  <!-- The top margin sits here, not on the `h1`: the browser's own
       heading margin would count when the chips are centred on it. -->
  <header class="record-header d-flex flex-wrap align-center ga-3 mt-5 mb-2">
    <h1
      id="record-heading"
      class="text-headline-medium font-weight-medium my-0"
    >
      {{ title }}
    </h1>
    <div class="d-flex flex-wrap align-center ga-2">
      <v-chip
        prepend-icon="mdi-shape-outline"
        size="small"
        variant="outlined"
        label
        :to="spacePath(space)"
        :aria-label="`Space: ${spaceName}`"
      >
        {{ spaceName }}
      </v-chip>
      <StatusChip v-if="recordKindLabel" v-bind="recordKindLabel" />
      <StatusChip v-if="recordTypeLabel" v-bind="recordTypeLabel" />
      <StatusChip v-if="issueIndicator" v-bind="issueIndicator" />
    </div>
  </header>

  <p v-if="subtitle" class="text-body-medium text-medium-emphasis mt-0 mb-1">
    {{ subtitle }}
  </p>

  <p class="text-body-medium text-medium-emphasis mt-0 mb-2">
    {{ provenanceSentence }}
    <template v-if="errataLinkText">
      · {{ errataLinkText }} ·
      <a href="#errata" class="text-primary">View errata</a>
    </template>
  </p>

  <p v-if="showAcceptedCandidateNote" class="text-body-medium mt-0 mb-4">
    <v-icon icon="mdi-check-decagram" color="success" size="small" aria-hidden="true" />
    <template v-if="recordKind === 'erratum'">
      Verified — this correction applies once published.
    </template>
    <template v-else>
      Accepted — this candidate is authoritative for implementation before
      publication.
    </template>
  </p>
</template>
