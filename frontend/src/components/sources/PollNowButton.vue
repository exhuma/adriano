<script setup lang="ts">
/**
 * "Poll now" of one registration, which also shows the state of its
 * open poll job: "Queued" while the runner has not started it, an
 * activity indicator while it runs. Vuetify lays the loader over the
 * hidden label, so the button keeps its size and nothing around it
 * moves (module-ux-principles "Stable click targets").
 *
 * An open job sets `loading`, not `disabled`: Vuetify fades a disabled
 * button to 26% opacity, which would make "Queued" unreadable.
 */
import { computed } from "vue";

import { jobIsSettled } from "@/composables/usePollJobs";
import type { PollJob } from "@/types/sources";
import { runnerIsLive } from "@/utils/labels";

const props = defineProps<{
  /** The newest job that covers the registration, if any. */
  job: PollJob | null;
  /** Title of the registration's namespace, for the tooltip. */
  namespaceTitle: string;
  /** Whether a poll request is on its way. */
  disabled: boolean;
}>();

const emit = defineEmits<{
  /** The operator asks for a poll. */
  poll: [];
}>();

const openJob = computed(() =>
  props.job && !jobIsSettled(props.job) ? props.job : null,
);

const queued = computed(() => openJob.value?.state === "pending");

const explanation = computed(() => {
  if (!queued.value) {
    return `The ${props.namespaceTitle} runner is reading this source.`;
  }
  return runnerIsLive(openJob.value!.runner)
    ? `Waits for the ${props.namespaceTitle} runner.`
    : `Waits until a runner for ${props.namespaceTitle} starts.`;
});

// `loading` stops the pointer, but not Enter on a focused button.
function request(): void {
  if (!openJob.value) {
    emit("poll");
  }
}
</script>

<template>
  <!-- The button takes neither pointer nor focus while a job is open,
       so the wrapper carries the focus stop and the tooltip. -->
  <span
    class="tooltip-activator d-inline-block"
    :tabindex="openJob ? 0 : undefined"
  >
    <v-btn
      color="primary"
      variant="tonal"
      prepend-icon="mdi-cloud-sync-outline"
      :loading="openJob !== null"
      :aria-disabled="openJob ? true : undefined"
      :disabled="disabled"
      @click="request"
    >
      Poll now
      <template v-if="queued" #loader>
        <span class="text-warning d-inline-flex align-center ga-1">
          <v-icon icon="mdi-timer-sand" aria-hidden="true" />
          Queued
        </span>
      </template>
    </v-btn>
    <v-tooltip
      v-if="openJob"
      activator="parent"
      location="bottom"
      :text="explanation"
    />
  </span>
</template>
