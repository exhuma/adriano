<script setup lang="ts">
/**
 * A text to copy as a whole: a secret that is shown once, or a command.
 */
import { useClipboard } from "@/composables/useClipboard";

withDefaults(
  defineProps<{
    /** The text, copied exactly like this. */
    text: string;
    /** What it is, for the names of the text and its button, such as
     *  "command". */
    label: string;
    /** Break long lines, for a text without line breaks of its own. */
    wrap?: boolean;
  }>(),
  { wrap: false },
);

const { outcome, copy } = useClipboard();
</script>

<template>
  <div>
    <pre
      class="overflow-auto ma-0 pa-3 border rounded text-body-small"
      :class="{ 'text-pre-wrap text-break': wrap }"
      tabindex="0"
      :aria-label="label"
    >{{ text }}</pre>
    <div class="d-flex flex-wrap align-center ga-2 mt-2">
      <v-btn
        color="primary"
        variant="tonal"
        prepend-icon="mdi-content-copy"
        :aria-label="`Copy ${label}`"
        @click="copy(text)"
      >
        Copy
      </v-btn>
      <span class="text-body-medium" role="status" aria-live="polite">
        <template v-if="outcome === 'copied'">Copied</template>
        <template v-else-if="outcome === 'failed'">
          Your browser doesn't allow this. Select the text and copy it.
        </template>
      </span>
    </div>
  </div>
</template>
