<script setup lang="ts">
/**
 * Icon button that copies a value to the clipboard and briefly shows
 * "Copied!" (module-ux-principles "Feedback & visibility of system
 * status"). Shared by `ShortIdCopy` (UUIDs), `ApprovalCard` (the
 * indexed digest) and `RecordProvenanceCard` (the file path), so the
 * copy behaviour has one implementation. Its focus-visible ring
 * comes from `App.vue`'s app-wide `.v-btn:focus-visible` rule, not a local style here.
 *
 * The visible "Copied!" text alone is not announced to assistive
 * tech: a `v-if`-toggled node carries no `aria-live`, and
 * even if it did, a live region usually has to already exist in the
 * DOM before its text changes to be picked up reliably. A permanent,
 * screen-reader-only `aria-live="polite"` region carries the
 * announcement instead; the visible text stays `aria-hidden` so nothing
 * is announced twice.
 */
import { useClipboard } from "@/composables/useClipboard";

defineProps<{
  /** Exact value written to the clipboard. */
  value: string;
  /** What the value is, used in the accessible name, e.g. "digest"
   *  or "full UUID". */
  label: string;
}>();

// A failure is silent here: the value is visible or in a tooltip.
const { outcome, copy } = useClipboard();
</script>

<template>
  <span class="copy-value d-inline-flex align-center ga-1">
    <v-btn
      icon="mdi-content-copy"
      size="x-small"
      variant="text"
      :title="value"
      :aria-label="
        outcome === 'copied' ? `Copied ${label} to clipboard` : `Copy ${label} to clipboard`
      "
      @click="copy(value)"
    />
    <span v-if="outcome === 'copied'" class="text-success" aria-hidden="true">Copied!</span>
    <span class="d-sr-only" role="status" aria-live="polite">
      {{ outcome === "copied" ? `${label} copied to clipboard.` : "" }}
    </span>
  </span>
</template>
