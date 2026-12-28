<script setup lang="ts">
/**
 * What somebody may do in a space. Reading is part of everything, so
 * there is always a valid choice: only the two others are asked for.
 */
import { computed } from "vue";

import ExplainedLabel from "@/components/ExplainedLabel.vue";
import type { Permission } from "@/types/auth";

const model = defineModel<Permission[]>({ required: true });

const more = computed({
  get: () => model.value.filter((permission) => permission !== "read"),
  set: (chosen) => {
    model.value = ["read", ...chosen];
  },
});
</script>

<template>
  <fieldset class="border-0 pa-0 ma-0">
    <legend class="text-body-medium pa-0">
      Reads every ADR of the space, also candidates. In addition:
    </legend>
    <v-checkbox v-model="more" value="review">
      <template #label>
        <ExplainedLabel text="Review" explanation="Accepts and rejects ADRs." />
      </template>
    </v-checkbox>
    <v-checkbox v-model="more" value="manage">
      <template #label>
        <ExplainedLabel
          text="Manage"
          explanation="Changes the settings, the people, the sources and the
            runners."
        />
      </template>
    </v-checkbox>
  </fieldset>
</template>
