<script setup lang="ts">
/**
 * Placeholder for a link into a namespace the reader cannot read: a
 * lock icon and the namespace id, nothing else. The backend withholds
 * the title, the resolution and the draft flag, and the page must not
 * hint at more. A reader who sees the record's namespace only at the
 * published level gets no namespace id either (`null`): the id of a
 * private namespace is not theirs to learn. Shared by `RecordLinksCard` and `RecordStatusBanners`
 * so the wording exists once.
 */
defineProps<{
  /** The id of the namespace the reader cannot read, or `null` when
   *  the backend withholds it. */
  namespace: string | null;
}>();
</script>

<template>
  <span class="text-medium-emphasis d-inline-flex align-center flex-wrap ga-1">
    <v-icon icon="mdi-lock-outline" size="small" aria-hidden="true" />
    <template v-if="namespace === null">
      ADR in another namespace (no access)
    </template>
    <template v-else>
      ADR in namespace <code>{{ namespace }}</code> (no access)
    </template>
  </span>
</template>
