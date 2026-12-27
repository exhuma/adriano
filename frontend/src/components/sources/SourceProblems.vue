<script setup lang="ts">
/**
 * What the latest sync of a source found, for the managers of its
 * space. Everybody else only learns that there is something: the
 * messages can name servers and paths, so the backend withholds them.
 */
import { computed } from "vue";

import type { SourceOut } from "@/types/sources";

const props = defineProps<{
  /** `SourceOut.problems`: `null` unless the caller manages the space. */
  problems: SourceOut["problems"];
}>();

const SHOWN = 5;

const shown = computed(() => (props.problems ?? []).slice(0, SHOWN));
const others = computed(() => (props.problems ?? []).length - SHOWN);
</script>

<template>
  <span
    v-if="problems === null"
    class="d-block text-body-medium text-medium-emphasis"
  >
    The managers of this space can see the details.
  </span>
  <ul v-else class="ma-0 ps-4">
    <li v-for="(problem, index) in shown" :key="index" class="text-body-medium">
      {{ [problem.subject, problem.message].filter(Boolean).join(": ") }}
    </li>
    <li v-if="others > 0" class="text-body-medium text-medium-emphasis">
      and {{ others }} more
    </li>
  </ul>
</template>
