<script setup lang="ts">
/**
 * Deliberate loading placeholder for a section of content
 * (module-ux-principles "Feedback & visibility of system status").
 * Announced to assistive tech via `role="status"`.
 *
 * It is mounted while the content loads. It takes up its space at once
 * but shows itself only after a delay, so a quick page does not flicker.
 */
import { useDelayedIndicator } from "@/composables/useDelayedIndicator";

defineProps<{
  /** Visible and screen-reader text describing what is loading. */
  text?: string;
}>();

const visible = useDelayedIndicator(() => true);
</script>

<template>
  <div
    class="loading-state d-flex flex-column align-center text-center
      ga-3 py-8 px-4"
    role="status"
  >
    <template v-if="visible">
      <v-progress-circular indeterminate color="primary" size="32" />
      <p class="text-body-medium text-medium-emphasis">
        {{ text ?? "Loading…" }}
      </p>
    </template>
  </div>
</template>

