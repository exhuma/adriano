<script setup lang="ts">
/**
 * One runner: whether it is there, and what it can read.
 */
import { computed } from "vue";

import StatusChip from "@/components/StatusChip.vue";
import type { RunnerOut } from "@/types/sources";
import { adapterLabel, runnerStatusLabel } from "@/utils/labels";

const props = defineProps<{
  /** The runner. */
  runner: RunnerOut;
  /** Whether the caller may delete it. */
  deletable: boolean;
}>();

defineEmits<{
  /** Delete it, after a question. */
  delete: [];
}>();

const kind = computed(() => {
  if (props.runner.built_in) {
    return "Shared runner, part of Adriano";
  }
  return props.runner.shared ? "Shared runner" : "Runner of this space";
});

/** What it said about itself; nothing before it was there. */
const offers = computed(() => {
  const { adapters, hosts, folders, credentials } = props.runner;
  if (!adapters.length) {
    return [];
  }
  return [
    `Reads: ${adapters.map(adapterLabel).join(", ")}`,
    hosts === null
      ? "From any server"
      : `From these servers only: ${hosts.join(", ") || "none"}`,
    ...(folders.length ? [`Folders: ${folders.join(", ")}`] : []),
    ...(credentials.length ? [`Access tokens: ${credentials.join(", ")}`] : []),
  ];
});
</script>

<template>
  <li class="d-flex flex-wrap align-start ga-2 py-4 border-t">
    <div class="flex-1-1 text-break">
      <div class="d-flex flex-wrap align-center ga-2">
        <span class="text-title-medium">{{ runner.name }}</span>
        <StatusChip v-bind="runnerStatusLabel(runner)" />
      </div>
      <div class="text-body-medium text-medium-emphasis">{{ kind }}</div>
      <div v-for="offer in offers" :key="offer" class="text-body-medium">
        {{ offer }}
      </div>
    </div>
    <v-btn
      v-if="deletable"
      color="error"
      variant="text"
      :aria-label="`Delete the runner ${runner.name}`"
      @click="$emit('delete')"
    >
      Delete
    </v-btn>
  </li>
</template>
