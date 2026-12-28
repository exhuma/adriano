<script setup lang="ts">
/**
 * "Sync now" of one source. While a sync is queued or running it does
 * nothing, and after a moment shows that it is busy.
 *
 * It is never `disabled`, which would drop the keyboard focus; it is
 * blocked instead (`readonly`, `aria-disabled` and a guard).
 */
import { computed } from "vue";

import { useDelayedIndicator } from "@/composables/useDelayedIndicator";
import type { SourceOut } from "@/types/sources";

const props = defineProps<{
  /** The source. */
  source: SourceOut;
}>();

const emit = defineEmits<{
  /** Read the source now. */
  sync: [];
}>();

const busy = computed(() => props.source.activity !== "idle");
const showLoader = useDelayedIndicator(() => busy.value);
const blocked = computed(() => busy.value || showLoader.value);

// `readonly` stops the pointer, but not Enter on the focused button.
function request(): void {
  if (!blocked.value) {
    emit("sync");
  }
}
</script>

<template>
  <v-btn
    color="primary"
    variant="tonal"
    prepend-icon="mdi-cloud-sync-outline"
    :aria-label="`Sync ${source.name} now`"
    :aria-disabled="blocked || undefined"
    :loading="showLoader"
    :readonly="blocked"
    :class="{ 'opacity-30': blocked && !showLoader }"
    @click="request"
  >
    Sync now
  </v-btn>
</template>
