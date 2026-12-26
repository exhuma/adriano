<script setup lang="ts">
/**
 * A warning for each namespace whose requested poll waits while no
 * runner is checked in. Polls run in the runner, so a queued job with
 * no live runner would otherwise just sit there unexplained. The page
 * places it below the table: it comes and goes, and above the table
 * it would move every button (module-ux-principles "Stable click
 * targets").
 */
import { computed } from "vue";

import { useAuth } from "@/composables/useAuth";
import type { NamespaceRunner } from "@/types/sources";
import { runnerIsLive } from "@/utils/labels";

const props = defineProps<{
  /** `GET /api/v1/sources/runners`, one entry per visible namespace. */
  runners: NamespaceRunner[];
}>();

const { namespaceTitle } = useAuth();

// Only namespaces with a pollable registration need a runner.
const waiting = computed(() =>
  props.runners.filter(
    (entry) =>
      entry.expected &&
      !runnerIsLive(entry.state) &&
      entry.jobs.some((job) => job.state === "pending"),
  ),
);
</script>

<template>
  <v-alert
    v-for="entry in waiting"
    :key="entry.namespace"
    type="warning"
    variant="tonal"
    density="compact"
    class="mt-4"
  >
    No runner for {{ namespaceTitle(entry.namespace) }} is checked in; the
    poll waits until one starts.
  </v-alert>
</template>
