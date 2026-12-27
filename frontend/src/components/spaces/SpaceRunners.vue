<script setup lang="ts">
/** The runners that may read the sources of a space, for its managers. */
import RunnersPanel from "@/components/runners/RunnersPanel.vue";
import type { SpaceOut } from "@/types/spaces";

defineProps<{
  /** The space, which the caller manages. */
  space: SpaceOut;
}>();
</script>

<template>
  <p class="text-body-medium text-medium-emphasis mt-0 mb-4">
    A runner is the program that reads the sources and delivers their files.
    <template v-if="space.accepts_shared_runners">
      This space also accepts the shared ones; you can change that under
      Overview.
    </template>
    <template v-else>
      This space doesn't accept shared runners; you can change that under
      Overview.
    </template>
  </p>
  <RunnersPanel
    :space="space.slug"
    empty-text="Nothing can read the sources of this space until a runner is
      connected."
  />
</template>
