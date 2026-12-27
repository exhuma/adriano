<script setup lang="ts">
/**
 * A date of a source: how long ago, and exactly when in the tooltip.
 */
import { formatDateTime, formatRelativeTime } from "@/utils/dates";

defineProps<{
  /** ISO date, or `null` if it never happened. */
  value: string | null;
}>();
</script>

<template>
  <!-- `d-inline-block py-1`: a focusable tooltip trigger needs a box
       of at least 24 px, not only its line of text. -->
  <span v-if="value" tabindex="0" class="tooltip-activator d-inline-block py-1">
    {{ formatRelativeTime(value) }}
    <span class="d-sr-only">({{ formatDateTime(value) }})</span>
    <v-tooltip
      activator="parent"
      location="bottom"
      :text="formatDateTime(value) ?? ''"
    />
  </span>
  <span v-else>Never</span>
</template>
