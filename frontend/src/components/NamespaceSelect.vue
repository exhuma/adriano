<script setup lang="ts">
/**
 * The namespace filter of the search and not-indexed filter bars: a
 * multi-select showing namespace titles while the selection (and the
 * URL) holds ids. It renders nothing unless there is more than one
 * namespace to choose from -- with a single namespace the filter
 * could only ever match everything. Pure and stateless: bound to the
 * caller's ref with `v-model`, the options are passed in.
 */
import { computed } from "vue";

import type { SelectOption } from "@/types/ui";

const props = defineProps<{
  /** The selected namespace ids; empty means every namespace. */
  modelValue: string[];
  /** The namespaces to offer (title shown, id as the value). */
  options: SelectOption<string>[];
  /** Whether the select is disabled (for example facets failed). */
  disabled?: boolean;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: string[]];
}>();

const selected = computed({
  get: () => props.modelValue,
  set: (value: string[]) => emit("update:modelValue", value ?? []),
});
</script>

<template>
  <v-select
    v-if="options.length > 1"
    v-model="selected"
    :items="options"
    label="Namespace"
    variant="outlined"
    multiple
    chips
    closable-chips
    min-width="180"
    max-width="360"
    :disabled="disabled"
  />
</template>
