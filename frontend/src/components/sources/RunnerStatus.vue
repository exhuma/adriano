<script setup lang="ts">
/**
 * The ingest runner of each namespace that needs one: a chip with the
 * runner's state (heartbeat and next poll in its tooltip), and a
 * warning for a namespace whose requested poll waits while no runner
 * is checked in. Polls run in the runner, so a queued job with no
 * live runner would otherwise just sit there unexplained.
 */
import { computed } from "vue";

import { useAuth } from "@/composables/useAuth";
import type { NamespaceRunner } from "@/types/sources";
import { formatDateTime, formatRelativeTime } from "@/utils/dates";
import StatusChip from "@/components/StatusChip.vue";
import { runnerIsLive, runnerStateLabel, type StatusLabel } from "@/utils/labels";

const props = defineProps<{
  /** `GET /api/v1/sources/runners`, one entry per visible namespace. */
  runners: NamespaceRunner[];
}>();

const { namespaceTitle } = useAuth();

interface RunnerChip extends StatusLabel {
  namespace: string;
  title: string;
  /** Heartbeat and next poll, one line each. */
  details: string[];
  waiting: boolean;
}

function whenText(prefix: string, value: string | null | undefined): string | null {
  const absolute = formatDateTime(value);
  if (!absolute) {
    return null;
  }
  return `${prefix} ${formatRelativeTime(value) ?? ""} (${absolute})`;
}

function details(entry: NamespaceRunner): string[] {
  if (entry.runner === null) {
    return ["No runner has checked in yet."];
  }
  return [
    whenText("Last heartbeat", entry.runner.heartbeat_at),
    entry.runner.stopped_at
      ? whenText("Stopped", entry.runner.stopped_at)
      : whenText("Next poll", entry.runner.next_poll_at),
  ].filter((line): line is string => line !== null);
}

// Only namespaces with a pollable registration need a runner.
const chips = computed<RunnerChip[]>(() =>
  props.runners
    .filter((entry) => entry.expected)
    .map((entry) => ({
      namespace: entry.namespace,
      title: namespaceTitle(entry.namespace),
      ...runnerStateLabel(entry.state),
      details: details(entry),
      waiting:
        !runnerIsLive(entry.state) &&
        entry.jobs.some((job) => job.state === "pending"),
    })),
);

const waiting = computed(() => chips.value.filter((chip) => chip.waiting));
</script>

<template>
  <div v-if="chips.length > 0" class="mb-4">
    <div class="d-flex flex-wrap align-center ga-2">
      <span class="text-label-large text-medium-emphasis">Runners</span>
      <!-- StatusChip takes no tooltip, so a wrapper carries the
           focus stop and the tooltip. -->
      <span
        v-for="chip in chips"
        :key="chip.namespace"
        class="tooltip-activator d-inline-block"
        tabindex="0"
        :data-testid="`runner-${chip.namespace}`"
      >
        <StatusChip
          :icon="chip.icon"
          :color="chip.color"
          :text="`${chip.title}: ${chip.text}`"
        />
        <v-tooltip activator="parent" location="bottom">
          <div v-for="line in chip.details" :key="line">{{ line }}</div>
        </v-tooltip>
      </span>
    </div>
    <v-alert
      v-for="chip in waiting"
      :key="chip.namespace"
      type="warning"
      variant="tonal"
      density="compact"
      class="mt-2"
    >
      No runner for {{ chip.title }} is checked in; the poll waits until one
      starts.
    </v-alert>
  </div>
</template>
