<script setup lang="ts">
/**
 * The Sources table's "Not indexed" cell: how many documents of one
 * source could not be indexed, linking to the not-indexed
 * list filtered to that source. A zero is plain text -- there
 * is nothing to follow.
 */
import { notIndexedListLocation } from "@/utils/notIndexedPaths";

defineProps<{
  /** Id of the source. */
  sourceId: string;
  /** Documents of this source that could not be indexed. */
  count: number;
}>();
</script>

<template>
  <router-link
    v-if="count > 0"
    :to="notIndexedListLocation(sourceId)"
    class="d-inline-block py-1 text-primary"
  >
    {{ count }} not indexed
  </router-link>
  <span v-else class="text-medium-emphasis">None</span>
</template>
