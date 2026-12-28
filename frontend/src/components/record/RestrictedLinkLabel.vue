<script setup lang="ts">
/**
 * Placeholder for a link into a space the reader cannot read: a
 * lock icon and the space id, nothing else. The backend withholds
 * the title, the resolution and the draft flag, and the page must not
 * hint at more. A reader who sees the record's space only at the
 * published level gets no space id either (`null`): the id of a
 * private space is not theirs to learn. Shared by `RecordLinksCard` and `RecordStatusBanners`
 * so the wording exists once.
 */
defineProps<{
  /** The id of the space the reader cannot read, or `null` when
   *  the backend withholds it. */
  space: string | null;
}>();
</script>

<template>
  <span class="text-medium-emphasis d-inline-flex align-center flex-wrap ga-1">
    <v-icon icon="mdi-lock-outline" size="small" aria-hidden="true" />
    <template v-if="space === null">
      ADR in another space (no access)
    </template>
    <template v-else>
      ADR in space <code>{{ space }}</code> (no access)
    </template>
  </span>
</template>
