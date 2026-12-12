<script setup lang="ts">
/**
 * Record detail page's errata section (`#errata`, the target of
 * `RecordHeader`'s "View errata" link): published errata first, then
 * a "Proposed errata" group for candidates pushed from a branch but
 * not yet merged, then a "Draft errata" group for errata whose authors
 * have not removed the draft flag yet (published or proposed). Hidden
 * entirely when there are none, so the empty state is simply absent
 * rather than an empty card.
 */
import { computed } from "vue";

import ErratumEntry from "@/components/record/ErratumEntry.vue";
import type { ErratumOut } from "@/types/records";
import { errataHeadingText } from "@/utils/labels";

const props = defineProps<{
  /** Published and candidate errata correcting this record. */
  errata: ErratumOut[];
}>();

/** One row per (UUID, ref): an erratum ADR may list a published row
 *  and candidates. */
function erratumKey(erratum: ErratumOut): string {
  return `${erratum.adr_uuid}@${erratum.ref}`;
}

/** Whether an erratum is a draft: it gets its own group, like it gets
 *  its own count in the errata summary. */
function isDraft(erratum: ErratumOut): boolean {
  return erratum.approval_state === "draft";
}

const published = computed(() =>
  props.errata.filter((e) => e.kind === "published" && !isDraft(e)),
);
const proposed = computed(() =>
  props.errata.filter((e) => e.kind === "candidate" && !isDraft(e)),
);
const drafts = computed(() => props.errata.filter(isDraft));

/** "Errata — N errata · M proposed · K draft" -- counts published,
 *  proposed (candidate) and draft errata apart, matching the header
 *  link's counts (`RecordHeader`'s `errataLinkText`), so the two
 *  never contradict each other. Never shows a bare "(0)" (R-13). */
const heading = computed(() =>
  errataHeadingText(
    published.value.length,
    proposed.value.length,
    drafts.value.length,
  ),
);
</script>

<template>
  <section v-if="errata.length > 0" id="errata" class="mb-4">
    <h2 class="text-title-large mb-2">{{ heading }}</h2>

    <ul v-if="published.length > 0" class="erratum-list ma-0 pa-0 d-flex flex-column ga-3">
      <ErratumEntry v-for="erratum in published" :key="erratumKey(erratum)" :erratum="erratum" />
    </ul>

    <template v-if="proposed.length > 0">
      <h3 class="text-title-small mt-3 mb-2">Proposed errata</h3>
      <ul class="erratum-list ma-0 pa-0 d-flex flex-column ga-3">
        <ErratumEntry v-for="erratum in proposed" :key="erratumKey(erratum)" :erratum="erratum" />
      </ul>
    </template>

    <template v-if="drafts.length > 0">
      <h3 class="text-title-small mt-3 mb-2">Draft errata</h3>
      <ul class="erratum-list ma-0 pa-0 d-flex flex-column ga-3">
        <ErratumEntry v-for="erratum in drafts" :key="erratumKey(erratum)" :erratum="erratum" />
      </ul>
    </template>
  </section>
</template>

<style scoped>
/* No Vuetify utility removes a <ul>'s marker. */
.erratum-list {
  list-style: none;
}
</style>
