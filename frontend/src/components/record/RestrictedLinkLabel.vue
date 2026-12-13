<script setup lang="ts">
/**
 * Placeholder for a link into a namespace the reader cannot read: a
 * lock icon and the namespace id, nothing else. The backend withholds
 * the title, the resolution and the draft flag, and the page must not
 * hint at more. Shared by `RecordLinksCard` and `RecordStatusBanners`
 * so the wording exists once.
 */
defineProps<{
  /** The id of the namespace the reader cannot read. */
  namespace: string;
}>();
</script>

<template>
  <span class="text-medium-emphasis d-inline-flex align-center flex-wrap ga-1">
    <v-icon icon="mdi-lock-outline" size="small" aria-hidden="true" />
    ADR in namespace <code>{{ namespace }}</code> (no access)
  </span>
</template>
