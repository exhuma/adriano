<script setup lang="ts">
/**
 * One source of a space: where it is read from, how the last sync
 * went, and what a manager can do with it.
 */
import { computed } from "vue";

import SourceNotIndexedCell from "@/components/SourceNotIndexedCell.vue";
import SourceDate from "@/components/sources/SourceDate.vue";
import SourceProblems from "@/components/sources/SourceProblems.vue";
import StatusChip from "@/components/StatusChip.vue";
import type { ManagedSourceOut, SourceOut } from "@/types/sources";
import {
  adapterLabel,
  sourceActivityText,
  sourceAddress,
  sourceStatusLabel,
} from "@/utils/labels";
import { pushTokensPath } from "@/utils/spacePaths";

const props = defineProps<{
  /** The source; with its settings for a manager. */
  source: SourceOut & Partial<ManagedSourceOut>;
  /** Whether the caller manages the space. */
  manages: boolean;
  /** Whether it is the first of the list. */
  first: boolean;
  /** Whether it is the last of the list. */
  last: boolean;
}>();

const emit = defineEmits<{
  /** Read it now. */
  sync: [];
  /** Change its settings. */
  edit: [];
  /** Remove it, after a question. */
  remove: [];
  /** Move it up (-1) or down (1). */
  move: [by: 1 | -1];
}>();

const where = computed(() => {
  const kind = adapterLabel(props.source.adapter);
  return props.source.settings
    ? `${kind}: ${sourceAddress(props.source as ManagedSourceOut)}`
    : kind;
});
const activity = computed(() => sourceActivityText(props.source));
const hasProblems = computed(() =>
  ["failed", "partial"].includes(props.source.last_status),
);

const moves = computed(() => [
  { by: -1 as const, word: "up", blocked: props.first },
  { by: 1 as const, word: "down", blocked: props.last },
]);

/** At the end of the list the button stays, so that it keeps the focus
 *  when a source arrives there, but does nothing. */
function move(by: 1 | -1, blocked: boolean): void {
  if (!blocked) {
    emit("move", by);
  }
}
</script>

<template>
  <v-card>
    <div class="d-flex align-start justify-space-between pt-3 px-4">
      <div class="text-break">
        <h2 class="text-title-large font-weight-regular my-0">
          {{ source.name }}
        </h2>
        <p class="text-body-medium text-medium-emphasis my-0">
          {{ where }}
        </p>
      </div>
      <div v-if="manages && !(first && last)" class="d-flex flex-0-0">
        <v-btn
          v-for="{ by, word, blocked } in moves"
          :key="word"
          :icon="`mdi-arrow-${word}`"
          variant="text"
          size="small"
          :title="blocked ? `Already at the ${by < 0 ? 'top' : 'end'}` : `Move ${word}`"
          :aria-label="`Move ${source.name} ${word}`"
          :aria-disabled="blocked || undefined"
          :class="{ 'opacity-30': blocked }"
          @click="move(by, blocked)"
        />
      </div>
    </div>

    <v-card-text>
      <div class="d-flex flex-wrap align-center ga-2">
        <StatusChip v-bind="sourceStatusLabel(source)" />
        <span
          class="text-body-medium"
          :class="
            source.waiting_for_runner ? 'text-warning' : 'text-medium-emphasis'
          "
          role="status"
        >
          {{ activity }}
        </span>
      </div>
      <SourceProblems
        v-if="hasProblems"
        :problems="source.problems"
        class="mt-2"
      />
      <p class="text-body-medium text-medium-emphasis mt-2 mb-0">
        Last success: <SourceDate :value="source.last_success_at" />
        <template v-if="source.not_indexed_count">
          ·
          <SourceNotIndexedCell
            :source-id="source.id"
            :count="source.not_indexed_count"
          />
        </template>
      </p>
    </v-card-text>

    <v-card-actions v-if="manages" class="flex-wrap px-4 pb-4">
      <v-btn
        color="primary"
        variant="tonal"
        prepend-icon="mdi-cloud-sync-outline"
        :aria-label="`Sync ${source.name} now`"
        :loading="source.activity !== 'idle'"
        @click="emit('sync')"
      >
        Sync now
      </v-btn>
      <v-btn
        color="primary"
        variant="text"
        :aria-label="`Edit ${source.name}`"
        @click="emit('edit')"
      >
        Edit
      </v-btn>
      <v-btn
        color="primary"
        variant="text"
        :aria-label="`Push tokens of ${source.name}`"
        :to="pushTokensPath(source.space, source.id)"
      >
        Push tokens
      </v-btn>
      <v-btn
        color="error"
        variant="text"
        :aria-label="`Remove ${source.name}`"
        @click="emit('remove')"
      >
        Remove
      </v-btn>
    </v-card-actions>
  </v-card>
</template>
