<script setup lang="ts">
/**
 * "Poll now" of one registration, which also shows the state of its
 * open poll job: "Queued" while the runner has not started it,
 * "Polling…" while it runs. A fresh job shows "Polling…" too, unless
 * no runner is checked in: a runner normally takes it at once, and
 * "Queued" would only flash. Vuetify lays the loader over the hidden
 * label, so the button keeps its size and nothing around it moves
 * (module-ux-principles "Stable click targets").
 *
 * The button is never really `disabled`: that would drop the keyboard
 * focus, and Vuetify's fading would make "Queued" unreadable. It is
 * blocked instead (`readonly`, `aria-disabled` and a guard).
 */
import { computed } from "vue";

import { jobIsSettled } from "@/composables/usePollJobs";
import type { PollJob } from "@/types/sources";
import { runnerIsLive } from "@/utils/labels";

const props = defineProps<{
  /** The newest job that covers the registration, if any. */
  job: PollJob | null;
  /** Whether the job was requested only a moment ago. */
  fresh: boolean;
  /** Title of the registration's namespace, for the tooltip. */
  namespaceTitle: string;
  /** Whether a poll request for the registration is on its way. */
  disabled: boolean;
}>();

const emit = defineEmits<{
  /** The operator asks for a poll. */
  poll: [];
}>();

const openJob = computed(() =>
  props.job && !jobIsSettled(props.job) ? props.job : null,
);

const queued = computed(
  () =>
    openJob.value?.state === "pending" &&
    !(props.fresh && runnerIsLive(openJob.value.runner)),
);

const explanation = computed(() => {
  if (!queued.value) {
    return `The ${props.namespaceTitle} runner is reading this source.`;
  }
  return runnerIsLive(openJob.value!.runner)
    ? `Waits for the ${props.namespaceTitle} runner.`
    : `Waits until a runner for ${props.namespaceTitle} starts.`;
});

const blocked = computed(() => props.disabled || openJob.value !== null);

// `readonly` stops the pointer, but not Enter on a focused button.
function request(): void {
  if (!blocked.value) {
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
      :readonly="blocked"
      :aria-disabled="blocked ? true : undefined"
      :class="{ 'opacity-30': disabled && openJob === null }"
      @click="request"
    >
      Poll now
      <template #loader>
        <span
          v-if="queued"
          class="text-warning d-inline-flex align-center ga-1"
        >
          <v-icon icon="mdi-timer-sand" aria-hidden="true" />
          Queued
        </span>
        <span v-else class="d-inline-flex align-center ga-2">
          <v-progress-circular
            indeterminate
            size="16"
            width="2"
            aria-hidden="true"
          />
          Polling…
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
